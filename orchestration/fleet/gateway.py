"""Loopback or private TLS inference endpoint. Management operations stay local."""
import http.client
import json
import ipaddress
import ssl
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import time
from urllib.parse import urlsplit

from .protocol import upstream, chunks, events
from . import messages


def connect(candidate, suffix, payload, timeout):
    cfg = candidate.provider_cfg
    url = urlsplit(cfg.base_url or os.environ[cfg.base_url_env])
    cls = {"https": http.client.HTTPSConnection, "http": http.client.HTTPConnection}[url.scheme]
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if cfg.api == "anthropic-messages":
        headers["anthropic-version"] = "2023-06-01"
    if cfg.api_key_env or cfg.api_key_file:
        key = os.environ.get(cfg.api_key_env or "")
        if not key and cfg.api_key_file:
            key = Path(cfg.api_key_file).expanduser().read_text().strip()
        if not key:
            raise ValueError("missing upstream credential")
        if cfg.api == "anthropic-messages":
            headers["x-api-key"] = key
        else:
            headers["Authorization"] = "Bearer " + key
    conn = cls(url.hostname, url.port, timeout=timeout)
    try:
        conn.request("POST", url.path.rstrip("/") + suffix, json.dumps(payload).encode(), headers)
        return conn.getresponse()
    except Exception:
        conn.close()
        raise


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, *args):
        pass  # Only the registry records request metadata.

    def do_POST(self):
        if self.server.broker and self.path in ("/v1/actions/claim", "/v1/actions/close"):
            return self.server.broker.post(self)
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return self.send_error(401)
        registry = self.server.registry
        try:
            attempt, candidate, expires = registry.begin(auth[7:])
        except (PermissionError, ValueError, OSError, KeyError):
            return self.send_error(403)
        outcome, usage = "invalid", {}
        streaming = False
        try:
            length = int(self.headers["Content-Length"] or 0)
            if not 0 < length <= 16 * 1024 * 1024:
                return self.send_error(413)
            body = json.loads(self.rfile.read(length))
            suffix, request = upstream(body, candidate)
            outcome = "upstream_error"
            remaining = expires - time.time()
            if remaining <= 0:
                return self.send_error(403)
            with connect(candidate, suffix, request, min(remaining, 300)) as response:
                if response.status != 200:
                    outcome = f"http_{response.status}"
                    registry.finish(attempt, outcome, usage, candidate.provider_cfg.hold_min)
                    attempt = None
                    return self.send_error(429 if response.status == 429 else 502)
                if response.headers.get_content_type() != "text/event-stream":
                    return self.send_error(502)
                streaming = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                stream = (messages.chunks(events(response), usage) if suffix == "/messages"
                          else chunks(response, suffix == "/responses", usage))
                for chunk in stream:
                    if time.time() >= expires:
                        raise TimeoutError
                    self.emit(chunk)
                registry.finish(attempt, "completed", usage)
                attempt = None
                self.wfile.write(b"data: [DONE]\n\n")
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            if streaming:
                self.emit({"error": {"message": "gateway stream failed"}})
            else:
                self.send_error(400 if outcome == "invalid" else 502)
        finally:
            if attempt is not None:
                registry.finish(attempt, outcome, usage)

    def emit(self, data):
        self.wfile.write(b"data: " + json.dumps(data).encode() + b"\n\n")


def server(registry, port, broker=None, *, listen="127.0.0.1", cert=None, key=None):
    address = ipaddress.IPv4Address(listen)
    if address.is_unspecified or address.is_multicast or not address.is_private:
        raise ValueError("expected a local or private IPv4 interface")
    if bool(cert) != bool(key) or not address.is_loopback and not cert:
        raise ValueError("remote listeners require a TLS certificate and key")
    context = None
    if cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)

    class Listener(ThreadingHTTPServer):
        def finish_request(self, request, client_address):
            if context is None:
                return super().finish_request(request, client_address)
            request.settimeout(30)
            try:
                with context.wrap_socket(request, server_side=True) as stream:
                    super().finish_request(stream, client_address)
            except (ssl.SSLError, TimeoutError, ConnectionError):
                return

    service = Listener((listen, port), Handler)
    service.registry = registry
    service.broker = broker
    return service
