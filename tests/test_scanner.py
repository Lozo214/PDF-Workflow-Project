"""Tests for file discovery and high-level QA scan behavior."""

from pypdf import PdfWriter
import pytest

from pdf_workflow_assistant.models import QA_MODE_FAST
from pdf_workflow_assistant.scanner import find_non_pdf_files, find_pdf_files
from pdf_workflow_assistant.workflow import QaScanCancelled, run_qa, summarize


def _write_blank_pdf(path):
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as file:
        writer.write(file)


def test_find_pdf_files_accepts_single_pdf(tmp_path):
    pdf_path = tmp_path / "single.pdf"
    _write_blank_pdf(pdf_path)

    assert find_pdf_files(pdf_path) == [pdf_path]


def test_find_pdf_files_ignores_single_non_pdf(tmp_path):
    text_path = tmp_path / "notes.txt"
    text_path.write_text("not a pdf", encoding="utf-8")

    assert find_pdf_files(text_path) == []


def test_run_qa_accepts_single_pdf(tmp_path):
    pdf_path = tmp_path / "Single_File.pdf"
    _write_blank_pdf(pdf_path)

    qa_result = run_qa(pdf_path)

    assert len(qa_result.inspections) == 1
    assert qa_result.inspections[0].file_name == "Single_File.pdf"
    assert qa_result.inspections[0].folder == "."


def test_run_qa_reports_subfolder_names(tmp_path):
    nested = tmp_path / "Box1"
    nested.mkdir()
    pdf_path = nested / "Nested_File.pdf"
    _write_blank_pdf(pdf_path)

    qa_result = run_qa(tmp_path)

    assert qa_result.inspections[0].folder == "Box1"


def test_run_qa_calls_progress_callback(tmp_path):
    first = tmp_path / "First.pdf"
    second = tmp_path / "Second.pdf"
    _write_blank_pdf(first)
    _write_blank_pdf(second)
    updates = []

    run_qa(tmp_path, progress_callback=lambda current, total, path: updates.append((current, total, path.name)))

    assert updates == [(1, 2, "First.pdf"), (2, 2, "Second.pdf")]


def test_run_qa_can_be_cancelled_before_next_file(tmp_path):
    first = tmp_path / "First.pdf"
    second = tmp_path / "Second.pdf"
    _write_blank_pdf(first)
    _write_blank_pdf(second)

    with pytest.raises(QaScanCancelled):
        run_qa(tmp_path, cancel_callback=lambda: True)


def test_run_qa_flags_pdf_over_page_limit(tmp_path):
    pdf_path = tmp_path / "Large_File.pdf"
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(width=612, height=792)
    with pdf_path.open("wb") as file:
        writer.write(file)

    qa_result = run_qa(pdf_path, max_pages_per_pdf=2)

    assert qa_result.inspections[0].exceeds_page_limit is True
    assert summarize(qa_result).files_over_page_limit == 1


def test_find_non_pdf_files_reports_skipped_files(tmp_path):
    pdf_path = tmp_path / "file.pdf"
    text_path = tmp_path / "notes.txt"
    nested = tmp_path / "Box1"
    nested.mkdir()
    image_path = nested / "image.jpg"
    _write_blank_pdf(pdf_path)
    text_path.write_text("notes", encoding="utf-8")
    image_path.write_text("image placeholder", encoding="utf-8")

    assert find_non_pdf_files(tmp_path) == [image_path, text_path]


def test_run_qa_includes_skipped_non_pdf_files(tmp_path):
    pdf_path = tmp_path / "file.pdf"
    text_path = tmp_path / "notes.txt"
    _write_blank_pdf(pdf_path)
    text_path.write_text("notes", encoding="utf-8")

    qa_result = run_qa(tmp_path)

    assert len(qa_result.inspections) == 1
    assert len(qa_result.skipped_files) == 1
    assert qa_result.skipped_files[0].file_name == "notes.txt"


def test_run_qa_counts_photos_and_photo_backs_separately(tmp_path):
    photo = tmp_path / "Portrait.JPG"
    back = tmp_path / "Portrait_BACK.tif"
    disk_image_photo = tmp_path / "Archive.img"
    unrelated = tmp_path / "notes.txt"
    for path in (photo, back, disk_image_photo, unrelated):
        path.write_bytes(b"test")

    qa_result = run_qa(tmp_path)
    summary = summarize(qa_result)

    assert [item.file_name for item in qa_result.photo_files] == ["Archive.img", "Portrait.JPG", "Portrait_BACK.tif"]
    assert summary.total_photos == 2
    assert summary.total_photo_backs == 1
    assert summary.skipped_non_pdf_files == 1


def test_fast_count_mode_skips_duplicate_content_check(tmp_path):
    first = tmp_path / "First.pdf"
    second = tmp_path / "Second.pdf"
    _write_blank_pdf(first)
    second.write_bytes(first.read_bytes())

    qa_result = run_qa(tmp_path, qa_mode=QA_MODE_FAST)

    assert [item.duplicate_content for item in qa_result.inspections] == [False, False]


def test_run_qa_accepts_single_photo(tmp_path):
    photo = tmp_path / "Portrait.png"
    photo.write_bytes(b"test")

    qa_result = run_qa(photo)

    assert len(qa_result.photo_files) == 1
    assert qa_result.photo_files[0].file_name == "Portrait.png"


def test_scanner_ignores_generated_equalization_folder(tmp_path):
    source = tmp_path / "Source.pdf"
    generated = tmp_path / "Equalized PDFs"
    generated.mkdir()
    _write_blank_pdf(source)
    _write_blank_pdf(generated / "Equalized_001.pdf")

    assert find_pdf_files(tmp_path) == [source]
