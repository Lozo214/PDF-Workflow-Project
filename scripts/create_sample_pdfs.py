from pathlib import Path
from shutil import copyfile

from pypdf import PdfWriter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOT = PROJECT_ROOT / "sample_data" / "project_with_errors"


def make_pdf(path: Path, pages: int = 1) -> None:
    writer = PdfWriter()

    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)

    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("wb") as file:
        writer.write(file)


def make_large_format_pdf(path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=792, height=1224)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        writer.write(file)


def make_cropped_pdf(path: Path) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=792, height=1224)
    page.cropbox.lower_left = (0, 0)
    page.cropbox.upper_right = (612, 792)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        writer.write(file)


def main() -> None:
    box1 = SAMPLE_ROOT / "Box1"
    box2 = SAMPLE_ROOT / "Box2"

    make_pdf(box1 / "Client_Box1_File001.pdf", pages=1)
    make_pdf(box1 / "bad file name.pdf", pages=2)
    make_pdf(box1 / "Duplicate_Content_A.pdf", pages=1)

    make_pdf(box2 / "Client_Box2_File001.pdf", pages=3)
    make_pdf(box2 / "Client_Box1_File001.pdf", pages=1)
    make_large_format_pdf(box2 / "Client_Box2_LargeFormat001.pdf")
    make_cropped_pdf(box2 / "Client_Box2_Cropped001.pdf")

    copyfile(
        box1 / "Duplicate_Content_A.pdf",
        box2 / "Duplicate_Content_B.pdf",
    )

    print(f"Created sample PDFs in: {SAMPLE_ROOT}")


if __name__ == "__main__":
    main()
"""Generate small synthetic PDFs for local demos and tests.

This script uses ``pypdf`` to create safe sample files under ``sample_data``. It
does not use customer documents and is separate from the production QA workflow.
"""
