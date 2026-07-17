"""Tests for PDF page counting, OCR mode behavior, and non-OCR detection."""

from pypdf import PdfWriter

from pdf_workflow_assistant.models import QA_MODE_FAST, QA_MODE_STANDARD
from pdf_workflow_assistant.pdf_analyzer import inspect_pdf


def test_inspect_pdf_records_non_ocr_page_numbers_for_blank_pages(tmp_path):
    pdf_path = tmp_path / "blank_pages.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)

    with pdf_path.open("wb") as file:
        writer.write(file)

    inspection = inspect_pdf(pdf_path, tmp_path)

    assert inspection.pages_with_text == 0
    assert inspection.pages_without_text == 2
    assert inspection.non_ocr_page_numbers == [1, 2]
    assert inspection.searchable_text is False


def test_fast_count_mode_skips_ocr_text_checks(tmp_path):
    pdf_path = tmp_path / "blank_pages.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)

    with pdf_path.open("wb") as file:
        writer.write(file)

    inspection = inspect_pdf(pdf_path, tmp_path, qa_mode=QA_MODE_FAST)

    assert inspection.searchable_text is None
    assert inspection.ocr_pages_checked == 0
    assert inspection.ocr_check_complete is False
    assert inspection.non_ocr_page_numbers == []


def test_standard_qa_samples_ocr_without_recording_exact_non_ocr_pages(tmp_path):
    pdf_path = tmp_path / "blank_pages.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)

    with pdf_path.open("wb") as file:
        writer.write(file)

    inspection = inspect_pdf(pdf_path, tmp_path, qa_mode=QA_MODE_STANDARD)

    assert inspection.searchable_text is False
    assert inspection.ocr_pages_checked == 2
    assert inspection.ocr_check_complete is False
    assert inspection.pages_without_text == 0
    assert inspection.non_ocr_page_numbers == []
