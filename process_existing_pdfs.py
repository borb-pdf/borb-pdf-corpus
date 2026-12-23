import io
import json
import pathlib
import typing

SRC_DIR: pathlib.Path = pathlib.Path(__file__).parent / "pdf"

DIGEST_DIR: pathlib.Path = pathlib.Path(__file__).parent / "digest"
FIRST_PAGE_PDF_DIR: pathlib.Path = pathlib.Path(__file__).parent / "first-page-pdf"
FIRST_PAGE_TXT_DIR: pathlib.Path = pathlib.Path(__file__).parent / "first-page-txt"
FIRST_PAGE_OPS_DIR: pathlib.Path = pathlib.Path(__file__).parent / "first-page-ops"
PDF_DIR: pathlib.Path = pathlib.Path(__file__).parent / "pdf"
TXT_DIR: pathlib.Path = pathlib.Path(__file__).parent / "txt"

#
# PRIVATE
#


def __store_text(src_file: pathlib.Path, dst_name: str) -> None:
    from PyPDF2 import PdfReader

    txt_in_pdf: str = ""
    try:
        reader = PdfReader(src_file)
        txt_in_pdf = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as error:
        print(f"ERROR extracting text from {src_file}: {error}")
        return
    with open(TXT_DIR / dst_name, "w", encoding="utf-8") as fh:
        fh.write(txt_in_pdf)


def __store_first_page_pdf(src_file: pathlib.Path, dst_name: str) -> None:
    from PyPDF2 import PdfReader, PdfWriter

    try:
        reader = PdfReader(src_file)
        writer = PdfWriter()
        writer.add_page(reader.pages[0])
        with io.BytesIO() as buffer:
            writer.write(buffer)
            (FIRST_PAGE_PDF_DIR / dst_name).write_bytes(buffer.getvalue())
    except Exception as error:
        print(f"ERROR extracting first page from {src_file}: {error}")


def __store_first_page_txt(src_file: pathlib.Path, dst_name: str) -> None:
    from PyPDF2 import PdfReader

    txt_in_pdf: str = ""
    try:
        reader = PdfReader(src_file)
        txt_in_pdf = reader.pages[0].extract_text() or ""
    except Exception as error:
        print(f"ERROR extracting first-page text from {src_file}: {error}")
        return
    with open(FIRST_PAGE_TXT_DIR / dst_name, "w", encoding="utf-8") as fh:
        fh.write(txt_in_pdf)


def __store_first_page_ops(
    src_file: pathlib.Path,
    dst_name: str,
) -> bool:
    """Store glyph origins and bounds in the PDF's page coordinate system."""
    try:
        from pdfminer.layout import LTChar
        from pdfminer.pdfdevice import PDFTextDevice
        from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
        from pdfminer.pdfpage import PDFPage
        from pdfminer.pdffont import PDFUnicodeNotDefined
        from pdfminer.utils import apply_matrix_pt

        class GlyphCollector(PDFTextDevice):
            """Collect character origins in unrotated PDF page space."""

            def __init__(self, resources):
                super().__init__(resources)
                self.glyphs: typing.List[typing.Dict[str, typing.Any]] = []

            def render_char(
                self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate
            ):
                # The interpreter has already applied the text and graphics matrices.
                try:
                    text = font.to_unichr(cid)
                except PDFUnicodeNotDefined:
                    text = "\ufffd"
                text = text or "\ufffd"

                # Let PDFMiner compute the glyph's dimensions and text advance.
                glyph = LTChar(
                    matrix,
                    font,
                    fontsize,
                    scaling,
                    rise,
                    text,
                    font.char_width(cid),
                    font.char_disp(cid),
                    ncs,
                    graphicstate,
                )
                x, y = apply_matrix_pt(matrix, (0, rise))

                # A glyph can map to multiple Unicode characters (e.g. a ligature).
                # Record each at the same origin so existing per-character tests
                # never invent positions by dividing up a text run.
                for character in text:
                    self.glyphs.append(
                        {
                            "text": character,
                            "x": x,
                            "y": y,
                            "width": glyph.width,
                            "height": glyph.height,
                            "bbox": list(glyph.bbox),
                            "cid": cid,
                        }
                    )
                return glyph.adv

        # Interpret the exact first-page fixture used by the borb tests.
        # An identity initial CTM preserves the original PDF coordinates instead
        # of rotating the page or translating its MediaBox to the origin.
        resources = PDFResourceManager()
        collector = GlyphCollector(resources)
        interpreter = PDFPageInterpreter(resources, collector)
        with src_file.open("rb") as fh:
            page = next(PDFPage.get_pages(fh, maxpages=1), None)
            if page is None:
                raise ValueError("PDF contains no pages.")
            interpreter.render_contents(
                page.resources, page.contents, ctm=(1, 0, 0, 1, 0, 0)
            )

        FIRST_PAGE_OPS_DIR.mkdir(parents=True, exist_ok=True)
        dst = FIRST_PAGE_OPS_DIR / dst_name
        tmp = dst.with_suffix(".json.tmp")
        try:
            tmp.write_text(
                json.dumps(collector.glyphs, indent=3, sort_keys=True, allow_nan=False),
                encoding="utf-8",
            )
            tmp.replace(dst)
        finally:
            tmp.unlink(missing_ok=True)
        return True

    except Exception as error:
        print(f"ERROR extracting first-page glyphs from {src_file}: {error}")
        return False


#
# PUBLIC
#


def get_digest(file: pathlib.Path) -> str:
    """Return the SHA-256 digest of a file."""
    import hashlib

    hasher = hashlib.sha256()
    with open(file, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def process_file(pdf_file: pathlib.Path) -> None:
    """Generate any missing fixtures for a numbered corpus PDF."""

    # create the fixture directories if needed
    for directory in (
        DIGEST_DIR,
        TXT_DIR,
        FIRST_PAGE_PDF_DIR,
        FIRST_PAGE_TXT_DIR,
        FIRST_PAGE_OPS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    n: int = int(pdf_file.stem)

    # store digest
    tmp = DIGEST_DIR / f"{n:04d}.sha256"
    if not tmp.exists():
        print(f"\tdigest          : {tmp.name}")
        tmp.write_text(get_digest(pdf_file))

    # store txt
    tmp = TXT_DIR / f"{n:04d}.txt"
    if not tmp.exists():
        print(f"\ttext            : {tmp.name}")
        __store_text(src_file=pdf_file, dst_name=tmp.name)

    # store first-page-pdf
    tmp = FIRST_PAGE_PDF_DIR / f"{n:04d}.pdf"
    if not tmp.exists():
        print(f"\tfirst-page-pdf  : {tmp.name}")
        __store_first_page_pdf(src_file=pdf_file, dst_name=tmp.name)

    # store first-page-txt
    tmp = FIRST_PAGE_TXT_DIR / f"{n:04d}.txt"
    if not tmp.exists():
        print(f"\tfirst-page-txt  : {tmp.name}")
        __store_first_page_txt(src_file=pdf_file, dst_name=tmp.name)

    # store first-page-ops
    tmp = FIRST_PAGE_OPS_DIR / f"{n:04d}.json"
    if not tmp.exists():
        print(f"\tfirst-page-ops  : {tmp.name}")
        __store_first_page_ops(
            src_file=FIRST_PAGE_PDF_DIR / f"{n:04d}.pdf", dst_name=tmp.name
        )


def main() -> None:

    # fill the missing fixtures without modifying existing ones
    for pdf_file in sorted(SRC_DIR.glob("*.pdf")):
        print(f"Processing {pdf_file}")
        process_file(pdf_file=pdf_file)


if __name__ == "__main__":
    main()
