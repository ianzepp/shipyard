# syntax=docker/dockerfile:1
# Reference disposable runner image for Shipyard. See README.md for the contract.
FROM debian:bookworm-slim

ARG RUNNER_VERSION=2.321.0
ARG NODE_VERSION=22.19.0
ARG TARGETARCH

ENV RUNNER_HOME=/home/runner/actions-runner

# Runtime tools used by the orchestration scripts, plus the libraries the
# self-contained Actions runner needs on a slim Debian base.
RUN set -eux; \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
      ca-certificates \
      coreutils \
      curl \
      gh \
      git \
      gzip \
      jq \
      libicu72 \
      libkrb5-3 \
      liblttng-ust1 \
      libssl3 \
      libunwind8 \
      python3 \
      ripgrep \
      tar \
      zlib1g; \
    rm -rf /var/lib/apt/lists/*

# Node.js from the official dist tarball: Debian bookworm's nodejs is too old
# for current agent drivers (pi requires Node >= 22.19).
RUN set -eux; \
    arch="$(case "${TARGETARCH:-amd64}" in amd64) echo x64 ;; arm64) echo arm64 ;; *) echo "unsupported TARGETARCH: ${TARGETARCH}" >&2; exit 1 ;; esac)"; \
    base="https://nodejs.org/dist/v${NODE_VERSION}"; \
    tarball="node-v${NODE_VERSION}-linux-${arch}.tar.gz"; \
    curl -fsSLo "/tmp/${tarball}" "${base}/${tarball}"; \
    curl -fsSLo /tmp/SHASUMS256.txt "${base}/SHASUMS256.txt"; \
    grep " ${tarball}\$" /tmp/SHASUMS256.txt > /tmp/node.sha256; \
    (cd /tmp && sha256sum -c node.sha256); \
    tar -xzf "/tmp/${tarball}" -C /usr/local --strip-components=1 --no-same-owner; \
    rm -f "/tmp/${tarball}" /tmp/SHASUMS256.txt /tmp/node.sha256; \
    node --version; \
    npm --version

# The Actions runner itself is version-parameterized. It lives outside the
# persistent lane so a disposable container can register with a JIT config.
RUN set -eux; \
    arch="$(case "${TARGETARCH:-amd64}" in amd64) echo x64 ;; arm64) echo arm64 ;; *) echo "unsupported TARGETARCH: ${TARGETARCH}" >&2; exit 1 ;; esac)"; \
    useradd --create-home --uid 1000 --shell /bin/bash runner; \
    mkdir -p "${RUNNER_HOME}"; \
    curl -fsSLo /tmp/actions-runner.tar.gz \
      "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-${arch}-${RUNNER_VERSION}.tar.gz"; \
    tar -xzf /tmp/actions-runner.tar.gz -C "${RUNNER_HOME}"; \
    rm -f /tmp/actions-runner.tar.gz; \
    chown -R runner:runner "${RUNNER_HOME}"

COPY entrypoint.sh /usr/local/bin/shipyard-runner-entrypoint
RUN chmod 0755 /usr/local/bin/shipyard-runner-entrypoint

USER runner
WORKDIR /home/runner/actions-runner
ENTRYPOINT ["/usr/local/bin/shipyard-runner-entrypoint"]
