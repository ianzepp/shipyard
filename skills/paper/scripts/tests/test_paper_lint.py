"""Unit tests for skills/paper/scripts/paper-lint.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


def load_linter():
    script_path = Path(__file__).resolve().parent.parent / "paper-lint.py"
    spec = importlib.util.spec_from_file_location("paper_lint", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class PaperLintTest(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load_linter()

    def test_clean_paper_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "Two clear choices shape the design:\n"
                "\\begin{itemize}\n"
                "  \\item First choice.\n"
                "  \\item Second choice.\n"
                "\\end{itemize}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            (root / "refs.bib").write_text(
                "@article{smith2024,\n"
                "  author = {Ada Smith},\n"
                "  title = {Fast {GPU} Kernels in Practice},\n"
                "  journal = {PACMPL},\n"
                "  year = {2024}\n"
                "}\n",
                encoding="utf-8",
            )
            findings = self.mod.lint_paper(root)
            self.assertEqual(findings, [])

    def test_detects_list_count_placeholder_jargon_overclaim_and_megaparagraph(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jargon = root / "jargon.txt"
            jargon.write_text("# comment\nTensorHost\nLocalePack\n", encoding="utf-8")

            long_para = " ".join(["word"] * 260)
            (root / "section.tex").write_text(
                "Three structural choices define the surface:\n"
                "\\begin{itemize}\n"
                "  \\item Choice one mentions TensorHost and zero ambiguity.\n"
                "  \\item Choice two has TODO fill in numbers.\n"
                "\\end{itemize}\n\n"
                f"{long_para}\n",
                encoding="utf-8",
            )
            findings = self.mod.lint_paper(root, jargon_file=jargon)
            codes = {f.code for f in findings}
            self.assertIn("TEX_LIST_COUNT_MISMATCH", codes)
            self.assertIn("TEX_JARGON", codes)
            self.assertIn("TEX_OVERCLAIM", codes)
            self.assertIn("TEX_PLACEHOLDER", codes)
            self.assertIn("TEX_MEGA_PARAGRAPH", codes)

    def test_detects_log_and_bib_defects(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text("Clean text.\n", encoding="utf-8")
            (root / "refs.bib").write_text(
                "@inproceedings{doe2025,\n"
                "  author = {Jane Doe},\n"
                "  title = {Scaling GPU Compilers with LLVM},\n"
                "  booktitle = {PACMPL},\n"
                "  year = {2025}\n"
                "}\n",
                encoding="utf-8",
            )
            log = root / "build.log"
            log.write_text(
                "Overfull \\hbox (12.3pt too wide) in paragraph at lines 10--12\n"
                "Missing character: There is no ⇇ in font cmr10!\n"
                "LaTeX Warning: Citation `missing2026' on page 2 undefined on input line 42.\n",
                encoding="utf-8",
            )
            findings = self.mod.lint_paper(root, log_path=log)
            codes = [f.code for f in findings]
            self.assertIn("BIB_JOURNAL_AS_INPROCEEDINGS", codes)
            self.assertIn("BIB_UNPROTECTED_ACRONYM", codes)
            self.assertIn("LOG_OVERFULL_HBOX", codes)
            self.assertIn("LOG_MISSING_GLYPH", codes)
            self.assertIn("LOG_UNDEFINED_REF", codes)

    def test_cli_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text("This always faster claim needs nuance.\n", encoding="utf-8")
            self.assertEqual(self.mod.main(["--paper-dir", str(root)]), 0)
            self.assertEqual(self.mod.main(["--paper-dir", str(root), "--strict"]), 1)

            (root / "main.tex").write_text("TODO add benchmark table.\n", encoding="utf-8")
            self.assertEqual(self.mod.main(["--paper-dir", str(root)]), 1)

    def test_missing_explicit_log_or_jargon_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text("Clean prose.\n", encoding="utf-8")
            missing_log = root / "nonexistent.log"
            missing_jargon = root / "nonexistent-jargon.txt"

            self.assertEqual(self.mod.main(["--paper-dir", str(root), "--log", str(missing_log)]), 2)
            self.assertEqual(self.mod.main(["--paper-dir", str(root), "--jargon-file", str(missing_jargon)]), 2)
            with self.assertRaises(FileNotFoundError):
                self.mod.lint_paper(root, log_path=missing_log)

    def test_detects_accent_escape_listing_figure_mismatch_bib_sort_and_hyperref(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "See Listing~\\ref{fig:ex1} and note \\code{\\\" } warns.\n"
                "\\begin{figure}[h]\n"
                "\\caption{Example}\n"
                "\\label{fig:ex1}\n"
                "\\end{figure}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            (root / "refs.bib").write_text(
                "@article{steele1999,\n"
                "  author = {Guy L. Steele Jr.},\n"
                "  title = {Growing a Language},\n"
                "  journal = {Higher-Order and Symbolic Computation},\n"
                "  year = {1999}\n"
                "}\n"
                "@misc{docs2026,\n"
                "  title = {Living Reference},\n"
                "  howpublished = {\\url{https://example.org/spec}}\n"
                "}\n"
                "@misc{dated2026,\n"
                "  title = {Dated Reference},\n"
                "  howpublished = {\\url{https://example.org/dated}},\n"
                "  note = {Accessed 2026-12-07}\n"
                "}\n",
                encoding="utf-8",
            )
            log = root / "build.log"
            log.write_text(
                "Package hyperref Warning: Token not allowed in a PDF string (Unicode):\n",
                encoding="utf-8",
            )
            findings = self.mod.lint_paper(root, log_path=log)
            codes = [f.code for f in findings]
            self.assertIn("TEX_ACCENT_ESCAPE", codes)
            self.assertIn("TEX_LISTING_FIGURE_MISMATCH", codes)
            self.assertIn("BIB_JUNIOR_NAME_SORT", codes)
            self.assertIn("BIB_UNDATED_URL", codes)
            self.assertIn("LOG_HYPERREF_PDFSTRING", codes)
            # Dated @misc must not trigger BIB_UNDATED_URL
            undated = [f for f in findings if f.code == "BIB_UNDATED_URL"]
            self.assertEqual(len(undated), 1)
            self.assertIn("docs2026", undated[0].message)

    def test_detects_table_shrink_rigid_placeins_and_vbox_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.tex").write_text(
                "\\documentclass{article}\n"
                "\\usepackage[section]{placeins}\n"
                "\\newcommand{\\fitwidth}[1]{\\adjustbox{max width=\\linewidth}{#1}}\n"
                "\\begin{document}\n"
                "\\begin{table}[tb]\n"
                "  \\fitwidth{\\begin{tabular}{ll} A & B \\\\ \\end{tabular}}\n"
                "\\end{table}\n"
                "\\begin{table}[htbp]\n"
                "  \\resizebox{\\linewidth}{!}{\\begin{tabular}{ll} C & D \\\\ \\end{tabular}}\n"
                "\\end{table}\n"
                "\\resizebox{\\linewidth}{!}{\n"
                "  \\begin{tabular}{ll} E & F \\\\ \\end{tabular}\n"
                "}\n"
                "\\begin{adjustbox}{max width=\\linewidth}\n"
                "  \\begin{tabularx}{\\linewidth}{lX} G & H \\\\ \\end{tabularx}\n"
                "\\end{adjustbox}\n"
                "\\fitwidth{\n"
                "  \\begin{tabular*}{\\linewidth}{ll} I & J \\\\ \\end{tabular*}\n"
                "}\n"
                "\\begin{figure}[htbp]\n"
                "  \\resizebox{\\linewidth}{!}{\n"
                "    \\begin{tikzpicture}\\end{tikzpicture}\n"
                "  }\n"
                "\\end{figure}\n"
                "\\begin{table}[htbp]\n"
                "  \\begin{tabularx}{\\linewidth}{lX} Clean & Unscaled \\\\ \\end{tabularx}\n"
                "\\end{table}\n"
                "\\end{document}\n",
                encoding="utf-8",
            )
            log = root / "build.log"
            log.write_text(
                "Overfull \\vbox (125.9pt too high) has occurred while \\output is active\n"
                "warning: Annotation out of page boundary.\n",
                encoding="utf-8",
            )
            findings = self.mod.lint_paper(root, log_path=log)
            shrink_findings = [f for f in findings if f.code == "TEX_TABLE_SHRINK"]
            # Must catch all 5 table shrinks (float + multiline non-float), but NOT \resizebox inside figure
            self.assertEqual(len(shrink_findings), 5)
            self.assertTrue(all(f.severity == "error" for f in shrink_findings))
            codes = {f.code for f in findings}
            self.assertIn("TEX_RIGID_SECTION_PLACEINS", codes)
            self.assertIn("LOG_OVERFULL_VBOX", codes)
            self.assertIn("LOG_ANNOTATION_OUT_OF_BOUNDS", codes)


if __name__ == "__main__":
    unittest.main()
