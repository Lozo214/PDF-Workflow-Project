from __future__ import annotations

from pathlib import Path

from .models import PdfInspection
from .page_size import PageSize, box_to_page_size, classify_page_size, is_larger_than_standard, sizes_differ


def inspect_pdf(path: Path, root_path: Path, standard_page_size: str = "A4") -> PdfInspection:
    """Read PDF metadata and capture any file-specific inspection issues."""
    inspection = PdfInspection(file_path=path, root_path=root_path)
    inspection.file_size_bytes = path.stat().st_size

    # Import pypdf inside the function so the program can report a useful issue
    # for missing dependencies instead of crashing during module import.
    try:
        from pypdf import PdfReader
    except ImportError:
        inspection.issues.append("Missing dependency: install pypdf to inspect PDFs")
        return inspection

    # Corrupted or encrypted PDFs should not stop the entire project scan. Each
    # failed file gets an issue message and the workflow continues.
    try:
        reader = PdfReader(str(path))
        inspection.page_count = len(reader.pages)
        inspection.can_open = True
    except Exception as exc:
        inspection.issues.append(f"Could not open PDF: {exc}")
        return inspection

    _inspect_page_sizes(reader.pages, inspection, standard_page_size)

    _inspect_page_text(reader.pages, inspection)

    return inspection


def _inspect_page_text(pages, inspection: PdfInspection) -> None:
    for index, page in enumerate(pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""

        if text.strip():
            inspection.pages_with_text += 1
            inspection.extracted_text += f"\n{text}"
        else:
            inspection.pages_without_text += 1
            inspection.non_ocr_page_numbers.append(index)

    inspection.searchable_text = inspection.pages_without_text == 0
    if inspection.pages_without_text:
        inspection.issues.append("Pages without searchable text found")


def _inspect_page_sizes(pages, inspection: PdfInspection, standard_page_size: str) -> None:
    seen_sizes: set[tuple[int, int]] = set()

    for index, page in enumerate(pages, start=1):
        media_size = box_to_page_size(page.mediabox)
        crop_size = box_to_page_size(page.cropbox)
        visible_size = crop_size
        size_category = classify_page_size(visible_size)

        if size_category == "Letter":
            inspection.letter_pages += 1
        elif size_category == "Legal":
            inspection.legal_pages += 1
        elif size_category == "Oversized":
            inspection.oversized_pages += 1
        else:
            inspection.other_page_sizes += 1

        if is_larger_than_standard(visible_size, standard_page_size):
            inspection.large_format_pages += 1
            inspection.large_page_numbers.append(index)

        if sizes_differ(media_size, crop_size):
            inspection.cropped_pages += 1

        if _area(visible_size) > _area(inspection.largest_page_size):
            inspection.largest_page_size = visible_size

        normalized = visible_size.normalized
        seen_sizes.add((round(normalized.width * 100), round(normalized.height * 100)))

    inspection.mixed_page_sizes = len(seen_sizes) > 1
    if inspection.cropped_pages:
        inspection.issues.append("Cropped pages found")


def _area(size: PageSize | None) -> float:
    if size is None:
        return 0
    return size.width * size.height
