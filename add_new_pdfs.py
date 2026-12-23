import argparse
import pathlib
import shutil
import typing

from process_existing_pdfs import (
    DIGEST_DIR,
    FIRST_PAGE_OPS_DIR,
    FIRST_PAGE_PDF_DIR,
    FIRST_PAGE_TXT_DIR,
    PDF_DIR,
    TXT_DIR,
    get_digest,
    process_file,
)

SRC_DIR: pathlib.Path = pathlib.Path.home() / "Downloads" / "new-pdfs"

#
# PUBLIC
#


def main(src_dir: pathlib.Path = SRC_DIR) -> None:

    # find all input PDFs, including PDFs in extracted ZIP subdirectories
    src_dir = src_dir.expanduser().resolve()
    if not src_dir.exists():
        raise FileNotFoundError(f"Source does not exist: {src_dir}")
    if src_dir == PDF_DIR.resolve() or PDF_DIR.resolve() in src_dir.parents:
        raise ValueError("The source must be outside the corpus pdf directory.")
    pdfs_to_do = sorted(
        (
            p
            for p in ([src_dir] if src_dir.is_file() else src_dir.rglob("*"))
            if p.is_file()
            and p.suffix.lower() == ".pdf"
            and PDF_DIR.resolve() not in p.resolve().parents
        ),
        key=lambda p: (p.name, str(p)),
    )
    if not pdfs_to_do:
        print(f"No PDFs found in {src_dir}")
        return

    # create the destination directories if needed
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)

    # get the digests of the existing PDFs (including any missing digests)
    pdf_digests: typing.Set[str] = set()
    for pdf_file in PDF_DIR.glob("*.pdf"):
        digest_file = DIGEST_DIR / f"{pdf_file.stem}.sha256"
        digest = digest_file.read_text().strip() if digest_file.exists() else ""
        pdf_digests.add(digest or get_digest(pdf_file))

    # preserve the IDs of pre-numbered files, including those later in the batch
    reserved_names: typing.Set[str] = {
        p.name.lower()
        for p in pdfs_to_do
        if p.stem.isascii() and p.stem.isdecimal() and p.stem == f"{int(p.stem):04d}"
    }

    # do not reuse IDs with leftover fixtures, even if the PDF is missing
    occupied_names: typing.Set[str] = {
        f"{p.stem}.pdf"
        for directory in (
            PDF_DIR,
            DIGEST_DIR,
            TXT_DIR,
            FIRST_PAGE_PDF_DIR,
            FIRST_PAGE_TXT_DIR,
            FIRST_PAGE_OPS_DIR,
        )
        if directory.exists()
        for p in directory.iterdir()
        if p.is_file()
    }

    # process
    for pdf_file in pdfs_to_do:
        new_digest = get_digest(pdf_file)
        if new_digest in pdf_digests:
            print(f"DUPLICATE {pdf_file}")
            continue

        # preserve pre-numbered filenames to keep provenance manifests valid
        if pdf_file.name.lower() in reserved_names:
            n: int = int(pdf_file.stem)
            if f"{n:04d}.pdf" in occupied_names:
                print(f"COLLISION {pdf_file}: ID {n:04d} already exists in the corpus")
                continue
        else:
            n = 0
            while f"{n:04d}.pdf" in occupied_names or f"{n:04d}.pdf" in reserved_names:
                n += 1

        # copy the PDF without modifying the source
        destination = PDF_DIR / f"{n:04d}.pdf"
        print(f"Importing {pdf_file} as {destination.name}")
        shutil.copyfile(pdf_file, destination)
        pdf_digests.add(new_digest)
        occupied_names.add(destination.name)

        # generate the same fixtures as the corpus repair script
        process_file(pdf_file=destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import PDFs into the corpus.")
    parser.add_argument(
        "source",
        nargs="?",
        type=pathlib.Path,
        default=SRC_DIR,
        help="PDF file or directory of PDFs (default: ~/Downloads/new-pdfs)",
    )
    main(src_dir=parser.parse_args().source)
