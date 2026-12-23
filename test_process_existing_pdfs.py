"""Regression tests for the corpus glyph reference generator."""

import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import process_existing_pdfs as corpus


def _create_pdf(path: pathlib.Path, content: bytes) -> None:
    """Write a one-page fixture using Helvetica and explicit PDF operators."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [10 20 400 600] "
        b"/Rotate 90 /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    startxref = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{startxref}\n%%EOF\n".encode()
    )
    path.write_bytes(data)


class TestCorpusGlyphReferences(unittest.TestCase):

    @staticmethod
    def _existing_fixture(root: pathlib.Path, pdf_bytes: bytes):
        """Create an existing, complete corpus fixture and its directory mapping."""
        directories = {
            "SRC_DIR": root / "pdf",
            "FIRST_PAGE_PDF_DIR": root / "first-page-pdf",
            "FIRST_PAGE_OPS_DIR": root / "first-page-ops",
            "DIGEST_DIR": root / "digest",
            "TXT_DIR": root / "txt",
            "FIRST_PAGE_TXT_DIR": root / "first-page-txt",
        }
        for directory in directories.values():
            directory.mkdir()
        (directories["SRC_DIR"] / "0000.pdf").write_bytes(pdf_bytes)
        (directories["FIRST_PAGE_PDF_DIR"] / "0000.pdf").write_bytes(pdf_bytes)
        (directories["FIRST_PAGE_OPS_DIR"] / "0000.json").write_text("[]")
        (directories["DIGEST_DIR"] / "0000.sha256").write_text("existing digest")
        (directories["TXT_DIR"] / "0000.txt").write_text("existing text")
        (directories["FIRST_PAGE_TXT_DIR"] / "0000.txt").write_text("existing page text")
        return directories

    def test_process_existing_files(self) -> None:
        """Generate missing glyph references without changing existing fixtures."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            pdf = root / "input.pdf"
            _create_pdf(
                pdf,
                b"q 0.5 0 0 0.5 0 0 cm BT /F1 20 Tf 50 Tz 3 Ts "
                b"1 0 0 1 100 200 Tm [(A) 500 (B)] TJ ET Q",
            )
            original = pdf.read_bytes()
            directories = self._existing_fixture(root, original)
            reference = directories["FIRST_PAGE_OPS_DIR"] / "0000.json"
            reference.unlink()

            with patch.multiple(corpus, **directories):
                corpus.main()

            glyphs = json.loads(reference.read_text(encoding="utf-8"))
            self.assertEqual((directories["SRC_DIR"] / "0000.pdf").read_bytes(), original)
            self.assertEqual((directories["FIRST_PAGE_PDF_DIR"] / "0000.pdf").read_bytes(), original)
            self.assertEqual((directories["DIGEST_DIR"] / "0000.sha256").read_text(), "existing digest")
            self.assertEqual((directories["TXT_DIR"] / "0000.txt").read_text(), "existing text")
            self.assertEqual((directories["FIRST_PAGE_TXT_DIR"] / "0000.txt").read_text(), "existing page text")
            self.assertEqual([glyph["text"] for glyph in glyphs], ["A", "B"])
            # 20pt Helvetica A has a 13.34pt advance; 50% Tz and 50% CTM
            # reduce it to 3.335pt. The TJ adjustment subtracts 2.5pt.
            self.assertAlmostEqual(glyphs[0]["x"], 50)
            self.assertAlmostEqual(glyphs[1]["x"], 50.835)
            self.assertAlmostEqual(glyphs[0]["y"], 101.5)
            self.assertAlmostEqual(glyphs[1]["y"], 101.5)

            # A second normal run must not regenerate an existing reference.
            reference.write_text("[]", encoding="utf-8")
            with patch.multiple(corpus, **directories):
                corpus.main()
            self.assertEqual(reference.read_text(encoding="utf-8"), "[]")


    def test_failed_regeneration_preserves_existing_reference(self) -> None:
        """A malformed PDF must not silently overwrite an existing reference."""
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            directories = self._existing_fixture(root, b"not a PDF")
            reference = directories["FIRST_PAGE_OPS_DIR"] / "0000.json"
            original = b'[{"text":"A","x":10,"y":20}]'
            reference.write_bytes(original)

            with patch.multiple(corpus, **directories):
                get_glyphs = getattr(corpus, "__store_first_page_ops")
                self.assertFalse(
                    get_glyphs(
                        directories["FIRST_PAGE_PDF_DIR"] / "0000.pdf", "0000.json"
                    )
                )
            self.assertEqual(reference.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
