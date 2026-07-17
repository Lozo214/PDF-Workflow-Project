"""Low-level PDF inspection helpers built on top of ``pypdf``.

This module opens one PDF at a time, records page counts, page sizes, crop-box
information, OCR/searchability status, and per-file issues. ``workflow.py`` calls
``inspect_pdf`` for each discovered PDF.
"""

from __future__ import annotations

from pathlib import Path

from .models import QA_MODE_DEEP, QA_MODE_FAST, QA_MODE_STANDARD, PdfInspection
from .page_size import PageSize, box_to_page_size, classify_page_size, is_larger_than_standard, sizes_differ


STANDARD_QA_SAMPLE_PAGES = 7


def inspect_pdf(
    path: Path,
    root_path: Path,
    standard_page_size: str = "A4",
    qa_mode: str = QA_MODE_DEEP,
) -> PdfInspection:
    """Read one PDF and fill a PdfInspection object.

    Page counts and page sizes always run because they drive production counts.
    OCR/text extraction depends on qa_mode because it is often the slowest part
    of large projects.
    """
    inspection = PdfInspection(file_path=path, root_path=root_path)
    inspection.file_size_bytes = path.stat().st_size
    inspection.ocr_check_mode = qa_mode

    # Import pypdf inside the function so the program can report a useful issue
    # for missing dependencies instead of crashing during module import.
    try:
        from pypdf import PdfReader
    except ImportError:
        inspection.issues.append("Missing dependency: install pypdf to inspect PDFs")
        inspection.ocr_check_complete = False
        return inspection

    # Corrupted or encrypted PDFs should not stop the entire project scan. Each
    # failed file gets an issue message and the workflow continues.
    try:
        reader = PdfReader(str(path))
        inspection.page_count = len(reader.pages)
        inspection.can_open = True
    except Exception as exc:
        inspection.issues.append(f"Could not open PDF: {exc}")
        inspection.ocr_check_complete = False
        return inspection

    _inspect_page_sizes(reader.pages, inspection, standard_page_size)

    # QA mode controls how much text extraction work the app performs:
    # Fast = no OCR check, Standard = sample pages, Deep = every page.
    if qa_mode == QA_MODE_FAST:
        inspection.ocr_check_complete = False
    elif qa_mode == QA_MODE_STANDARD:
        _inspect_sampled_page_text(reader.pages, inspection)
    else:
        _inspect_all_page_text(reader.pages, inspection)

    return inspection


def _inspect_all_page_text(pages, inspection: PdfInspection) -> None:
    """Deep OCR Check: inspect every page and record exact non-OCR page numbers."""
    for index, page in enumerate(pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""

        inspection.ocr_pages_checked += 1
        if text.strip():
            inspection.pages_with_text += 1
            inspection.extracted_text += f"\n{text}"
        else:
            inspection.pages_without_text += 1
            inspection.non_ocr_page_numbers.append(index)

    inspection.searchable_text = inspection.pages_without_text == 0
    if inspection.pages_without_text:
        inspection.issues.append("Pages without searchable text found")


def _inspect_sampled_page_text(pages, inspection: PdfInspection) -> None:
    """Quickly estimate file-level searchability without checking every page."""
    page_indexes = _sample_page_indexes(len(pages))
    inspection.ocr_check_complete = False

    # Standard QA stops as soon as it finds searchable text. It is fast, but it
    # cannot prove every page was OCR'd or list exact non-OCR page numbers.
    for page_index in page_indexes:
        try:
            text = pages[page_index].extract_text() or ""
        except Exception:
            text = ""

        inspection.ocr_pages_checked += 1
        if text.strip():
            inspection.pages_with_text += 1
            inspection.extracted_text += f"\n{text}"
            inspection.searchable_text = True
            return

    inspection.searchable_text = False
    inspection.issues.append("No searchable text found in sampled pages")


def _sample_page_indexes(page_count: int) -> list[int]:
    """Choose a small spread of pages for Standard QA's quick OCR estimate."""
    if page_count <= 0:
        return []

    # Check the first few pages plus middle and last page. A set removes
    # duplicates for short files.
    indexes = set(range(min(page_count, STANDARD_QA_SAMPLE_PAGES)))
    indexes.add(page_count // 2)
    indexes.add(page_count - 1)
    return sorted(indexes)


def _inspect_page_sizes(pages, inspection: PdfInspection, standard_page_size: str) -> None:
    """Inspect each page's visible size and record map/large-page information."""
    seen_sizes: set[tuple[int, int]] = set()

    for index, page in enumerate(pages, start=1):
        # MediaBox is the full stored page. CropBox is the visible cropped area.
        # Production counts use the visible size because cropped pages are what
        # workers actually see in normal PDF viewers.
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

        # Keep the largest visible page size for the Details window/report.
        if _area(visible_size) > _area(inspection.largest_page_size):
            inspection.largest_page_size = visible_size

        # Store rounded dimensions so tiny PDF floating-point differences do not
        # make equal-sized pages appear mixed.
        normalized = visible_size.normalized
        seen_sizes.add((round(normalized.width * 100), round(normalized.height * 100)))

    inspection.mixed_page_sizes = len(seen_sizes) > 1
    if inspection.cropped_pages:
        inspection.issues.append("Cropped pages found")


def _area(size: PageSize | None) -> float:
    """Return page area in square inches, treating missing size as zero."""
    if size is None:
        return 0
    return size.width * size.height
