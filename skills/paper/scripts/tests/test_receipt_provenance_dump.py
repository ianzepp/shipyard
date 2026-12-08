"""Unit tests for skills/paper/scripts/receipt-provenance-dump.py."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


def load_dumper():
    script_path = Path(__file__).resolve().parent.parent / "receipt-provenance-dump.py"
    spec = importlib.util.spec_from_file_location("receipt_provenance_dump", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ReceiptProvenanceDumpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load_dumper()

    def test_extracts_gpu_csv_si_iec_and_unrecorded_fields(self) -> None:
        doc = {
            "schema": "bench-v1",
            "date": "2026-12-07",
            "faber": {
                "release_tag": "tool-v1.0.0",
                "version_output": "tool 1.0.0",
                "identity": {"sourceCommit": "abc123"},
            },
            "torch_env": "2.12.0+cu132 13.2 8",
            "hardware": {
                "gpus_csv": (
                    "index, name, memory.total [MiB], driver_version, compute_cap, "
                    "clocks.current.sm [MHz], clocks.max.sm [MHz], clocks.current.memory [MHz], "
                    "clocks.max.memory [MHz], power.limit [W]\n"
                    "0, NVIDIA B300 SXM6 PC, 275040 MiB, 595.112.07, 10.3, 120 MHz, 2032 MHz, 3996 MHz, 3996 MHz, 1100.00 W\n"
                    "1, NVIDIA B300 SXM6 PC, 275040 MiB, 595.112.07, 10.3, 120 MHz, 2032 MHz, 3996 MHz, 3996 MHz, 1100.00 W\n"
                ),
                "gpus_csv_1x_alt": (
                    "index, name, memory.total [MiB], driver_version, compute_cap, "
                    "clocks.max.sm [MHz], clocks.max.memory [MHz], power.limit [W]\n"
                    "0, NVIDIA B300 SXM6 AC, 275040 MiB, 595.112.07, 10.3, 2032 MHz, 3996 MHz, 1100.00 W\n"
                ),
                "nvcc_version": "nvcc: NVIDIA\nCuda compilation tools, release 13.2, V13.2.86\n",
            },
            "workload": {
                "exllamav3": {"ok": True, "rows": [{"label": "big", "status": "ERR", "error": "illegal memory access"}]},
                "nvcc": {"compile": {"arch": "sm_103a"}, "forcing_mode": "fixed_spin_pre_fix"},
                "runs": [
                    {"label": "small", "reps": 3, "exec_ms": {"samples": [1.0, 1.1, 1.2]}},
                    {"label": "huge", "reps": 2, "exec_ms": {"samples": [80.0, 81.0]}},
                ],
            },
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "b300.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            rec = self.mod.audit_receipt(p, default_reps=3, base_dir=Path(td))

        self.assertEqual(rec.tool_release, "tool-v1.0.0")
        self.assertEqual(rec.tool_version, "tool 1.0.0")
        self.assertEqual(rec.source_commit, "abc123")
        self.assertEqual(rec.summary_for("nvcc"), "Cuda compilation tools, release 13.2, V13.2.86")
        self.assertEqual(rec.nvcc_arches, ["sm_103a"])
        self.assertEqual(rec.summary_for("pytorch"), "2.12.0+cu132 13.2 8")
        # Unrecorded fields must stay explicitly marked <UNRECORDED>
        self.assertEqual(rec.summary_for("triton"), self.mod.UNRECORDED)
        self.assertEqual(rec.summary_for("container_image"), self.mod.UNRECORDED)
        exl_entries = rec.entries_for("exllamav3")
        self.assertEqual(len(exl_entries), 1)
        self.assertEqual(exl_entries[0].path, "workload.exllamav3")
        self.assertEqual(exl_entries[0].value, self.mod.UNRECORDED)

        # Two distinct GPU CSV groups (2x PC and 1x AC) with exact SI/IEC math
        self.assertEqual(len(rec.gpu_groups), 2)
        pc = next(g for g in rec.gpu_groups if "PC" in g.name)
        ac = next(g for g in rec.gpu_groups if "AC" in g.name)
        self.assertEqual(pc.count, 2)
        self.assertAlmostEqual(pc.per_gpu_gib, 268.59, places=2)
        self.assertAlmostEqual(pc.per_gpu_gb, 288.40, places=2)
        self.assertEqual(ac.count, 1)
        self.assertEqual(ac.power_limit, "1100.00 W")

        # Repeat anomalies flag reps=2 and 2-element sample lists
        rep_fields = {(a.label, a.field, a.observed) for a in rec.repeat_anomalies}
        self.assertIn(("label=huge", "reps", 2), rep_fields)
        self.assertIn(("label=huge", "exec_ms.samples", 2), rep_fields)

        # Non-ok status captured verbatim
        self.assertEqual(len(rec.status_anomalies), 1)
        self.assertEqual(rec.status_anomalies[0].status, "ERR")
        self.assertIn("illegal memory access", rec.status_anomalies[0].detail)

        # Forcing mode recorded
        self.assertTrue(any("fixed_spin_pre_fix" in fm for fm in rec.forcing_modes))

    def test_preserves_per_run_toolchain_provenance_on_mixed_recording(self) -> None:
        """Never collapse nested per-run versions onto sibling runs that omitted them."""
        doc = {
            "date": "2026-12-07",
            "runs": [
                {
                    "label": "run_new",
                    "pytorch_version": "2.12.0+cu132",
                    "triton_version": "3.3.0",
                    "container_image": "org/cuda:13.2",
                    "hardware": {"nvcc_version": "Cuda compilation tools, release 13.2, V13.2.86"},
                },
                {
                    "label": "run_old_partial",
                    "pytorch_version": "2.8.0+cu128",
                    # omits triton_version, container_image, and nvcc_version
                },
                {
                    "label": "run_unrecorded",
                    # omits all four toolchain fields
                },
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "mixed.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            rec = self.mod.audit_receipt(p, default_reps=3)

        pt = {(e.path, e.value) for e in rec.entries_for("pytorch")}
        self.assertEqual(
            pt,
            {
                ("runs[0].pytorch_version", "2.12.0+cu132"),
                ("runs[1].pytorch_version", "2.8.0+cu128"),
                ("runs[2]", self.mod.UNRECORDED),
            },
        )
        tr = {(e.path, e.value) for e in rec.entries_for("triton")}
        self.assertEqual(
            tr,
            {
                ("runs[0].triton_version", "3.3.0"),
                ("runs[1]", self.mod.UNRECORDED),
                ("runs[2]", self.mod.UNRECORDED),
            },
        )
        ct = {(e.path, e.value) for e in rec.entries_for("container_image")}
        self.assertEqual(
            ct,
            {
                ("runs[0].container_image", "org/cuda:13.2"),
                ("runs[1]", self.mod.UNRECORDED),
                ("runs[2]", self.mod.UNRECORDED),
            },
        )
        nv = {(e.path, e.value) for e in rec.entries_for("nvcc")}
        self.assertEqual(
            nv,
            {
                ("runs[0].hardware.nvcc_version", "Cuda compilation tools, release 13.2, V13.2.86"),
                ("runs[1]", self.mod.UNRECORDED),
                ("runs[2]", self.mod.UNRECORDED),
            },
        )
        md = self.mod.render_markdown([rec], [], default_reps=3)
        self.assertIn("2.12.0+cu132 @runs[0].pytorch_version", md)
        self.assertIn("2.8.0+cu128 @runs[1].pytorch_version", md)
        self.assertIn("<UNRECORDED> @runs[2]", md)

    def test_extracts_nested_environment_and_pytorch_block_versions(self) -> None:
        """Detect mixed toolchain versions inside arbitrary nested blocks and pytorch.version."""
        doc = {
            "date": "2026-12-07",
            "runs": [
                {
                    "label": "nested_env",
                    "environment": {
                        "pytorch": {"version": "2.12.0+cu132"},
                        "triton": {"version": "3.3.0"},
                        "container_image": "org/cuda:13.2",
                    },
                },
                {
                    "label": "missing_env",
                },
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "nested.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            rec = self.mod.audit_receipt(p, default_reps=3)

        self.assertEqual(
            {(e.path, e.value) for e in rec.entries_for("pytorch")},
            {
                ("runs[0].environment.pytorch.version", "2.12.0+cu132"),
                ("runs[1]", self.mod.UNRECORDED),
            },
        )
        self.assertEqual(
            {(e.path, e.value) for e in rec.entries_for("triton")},
            {
                ("runs[0].environment.triton.version", "3.3.0"),
                ("runs[1]", self.mod.UNRECORDED),
            },
        )
        self.assertEqual(
            {(e.path, e.value) for e in rec.entries_for("container_image")},
            {
                ("runs[0].environment.container_image", "org/cuda:13.2"),
                ("runs[1]", self.mod.UNRECORDED),
            },
        )

    def test_extracts_host_hardware_and_verbatim_error_notes(self) -> None:
        doc = {
            "date": "2026-12-07",
            "pytorch_version": "2.8.0+cu128",
            "nvcc_flags": "-O3 -arch=sm_100a",
            "notes": "PyTorch 2.8.0 torch.compile (Triton) fails on sm_103 (ptxas fatal: Value 'sm_103a' is not defined for option 'gpu-name').",
            "apple_m1": {
                "hardware": {
                    "cpu_brand": "Apple M1",
                    "os": "macOS-27.2.1",
                    "memsize_bytes": "8589934592",
                    "logical_cpus": "8",
                    "total_number_of_cores": "8",
                    "metal_support": "Metal 4",
                }
            },
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "legacy.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            rec = self.mod.audit_receipt(p, default_reps=3)

        self.assertEqual(rec.summary_for("pytorch"), "2.8.0+cu128")
        self.assertEqual(rec.nvcc_arches, ["sm_100a"])
        self.assertEqual(len(rec.host_hardware), 1)
        self.assertAlmostEqual(rec.host_hardware[0].mem_gib, 8.00, places=2)
        self.assertAlmostEqual(rec.host_hardware[0].mem_gb, 8.59, places=2)
        self.assertTrue(any("ptxas fatal: Value 'sm_103a'" in n for n in rec.verbatim_error_notes))

    def test_mirror_parity_detects_exact_match_and_metadata_diff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src_dir = root / "proof"
            mir_dir = root / "demos"
            src_dir.mkdir()
            mir_dir.mkdir()

            a = {"date": "2026-12-07", "rows": [{"v": 1.0}], "forcing_mode": "dynamic_crust_flip"}
            b_same = dict(a)
            b_diff = {"date": "2026-12-07", "rows": [{"v": 1.0}]}

            (src_dir / "same.json").write_text(json.dumps(a), encoding="utf-8")
            (mir_dir / "2026-12-07-v1.33.0-renamed-same.json").write_text(json.dumps(b_same), encoding="utf-8")
            (src_dir / "workload-alpha" / "runs" / "2026-12-07-v1.33.0").mkdir(parents=True)
            (src_dir / "workload-alpha" / "runs" / "2026-12-07-v1.33.0" / "rtx5070_3way.json").write_text(json.dumps(a), encoding="utf-8")
            (mir_dir / "alpha-v2" / "receipts").mkdir(parents=True)
            (mir_dir / "alpha-v2" / "receipts" / "2026-12-07-v1.33.0-rtx5070-3way.json").write_text(json.dumps(b_diff), encoding="utf-8")
            (mir_dir / "beta-v2" / "receipts").mkdir(parents=True)
            (mir_dir / "beta-v2" / "receipts" / "2026-12-07-v1.33.0-rtx5070-3way.json").write_text(json.dumps({"other": 1}), encoding="utf-8")

            buf = io.StringIO()
            with patch.object(sys, "stdout", buf):
                rc = self.mod.main([
                    "--receipts", str(src_dir),
                    "--base-dir", str(src_dir),
                    "--mirror-dir", str(mir_dir),
                    "--format", "json",
                ])
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            by_name = {m["receipt"]: m for m in out["mirrors"]}
            self.assertEqual(by_name["same.json"]["status"], "exact_match")
            diff_key = "workload-alpha/runs/2026-12-07-v1.33.0/rtx5070_3way.json"
            self.assertEqual(by_name[diff_key]["status"], "json_diff")
            self.assertEqual(by_name[diff_key]["removed_paths"], ["forcing_mode"])
            self.assertEqual(by_name[diff_key]["changed_paths"], [])

    def test_cli_fails_closed_on_missing_paths_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(self.mod.main(["--receipts", str(root / "missing.json")]), 2)

            bad = root / "broken.json"
            bad.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(self.mod.main(["--receipts", str(bad)]), 1)


if __name__ == "__main__":
    unittest.main()
