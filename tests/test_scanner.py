from pypdf import PdfWriter

from pdf_workflow_assistant.scanner import find_non_pdf_files, find_pdf_files
from pdf_workflow_assistant.workflow import run_qa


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
