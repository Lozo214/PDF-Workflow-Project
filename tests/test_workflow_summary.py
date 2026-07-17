"""Tests for summarizing detailed QA rows into user-facing totals."""

from pathlib import Path

from pdf_workflow_assistant.models import PdfInspection, QaResult, SkippedFile
from pdf_workflow_assistant.workflow import summarize


def test_summarize_counts_qa_statuses():
    root = Path("project")
    inspections = [
        PdfInspection(
            file_path=root / "Good_File.pdf",
            root_path=root,
            file_size_bytes=1_500,
            page_count=10,
            can_open=True,
            searchable_text=True,
            pages_with_text=9,
            pages_without_text=1,
            large_format_pages=3,
            cropped_pages=1,
            mixed_page_sizes=True,
            filename_valid=True,
            project_profile_issues=["warning"],
            possible_misspellings=["Socail"],
        ),
        PdfInspection(
            file_path=root / "bad file.pdf",
            root_path=root,
            file_size_bytes=250,
            page_count=None,
            can_open=False,
            searchable_text=False,
            pages_with_text=0,
            pages_without_text=2,
            oversized_pages=1,
            large_format_pages=1,
            cropped_pages=2,
            filename_valid=False,
            duplicate_name=True,
            duplicate_content=True,
        ),
    ]

    result = QaResult(inspections=inspections, skipped_files=[SkippedFile(root / "notes.txt", root)])
    summary = summarize(result)

    assert summary.total_pdfs == 2
    assert summary.total_pages == 10
    assert summary.files_over_page_limit == 0
    assert summary.total_file_size_bytes == 1_750
    assert summary.large_format_pages == 4
    assert summary.files_with_large_pages == 2
    assert summary.oversized_pages == 1
    assert summary.cropped_pages == 3
    assert summary.files_with_mixed_page_sizes == 0
    assert summary.pages_with_text == 9
    assert summary.pages_without_text == 3
    assert summary.files_with_non_ocr_pages == 2
    assert summary.files_with_errors == 1
    assert summary.invalid_filenames == 1
    assert summary.duplicate_filenames == 1
    assert summary.duplicate_contents == 1
    assert summary.non_searchable_pdfs == 1
    assert summary.skipped_non_pdf_files == 1
    assert summary.files_with_profile_warnings == 1
    assert summary.files_with_possible_misspellings == 0
    assert summary.total_photos == 0
    assert summary.total_photo_backs == 0
