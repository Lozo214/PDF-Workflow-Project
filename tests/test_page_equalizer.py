"""Tests for PDF page equalization and manifest-safe output behavior."""

from pathlib import Path

from pypdf import PdfReader, PdfWriter

from pdf_workflow_assistant.page_equalizer import equalize_pdf_tree, equalize_pdfs, preview_equalization


def _write_pdf(path, page_count):
    writer = PdfWriter()
    for page_number in range(page_count):
        writer.add_blank_page(width=600 + page_number, height=800)
    with path.open("wb") as file:
        writer.write(file)


def test_equalize_pdfs_redistributes_pages_without_changing_sources(tmp_path):
    first = tmp_path / "A.pdf"
    second = tmp_path / "B.pdf"
    third = tmp_path / "C.pdf"
    _write_pdf(first, 6)
    _write_pdf(second, 3)
    _write_pdf(third, 4)

    output_paths = equalize_pdfs([first, second, third], tmp_path / "Equalized", 5)

    assert [len(PdfReader(path).pages) for path in output_paths] == [5, 5, 3]
    assert [len(PdfReader(path).pages) for path in (first, second, third)] == [6, 3, 4]
    output_widths = [float(page.mediabox.width) for path in output_paths for page in PdfReader(path).pages]
    assert output_widths == [600, 601, 602, 603, 604, 605, 600, 601, 602, 600, 601, 602, 603]


def test_equalize_pdfs_creates_nothing_when_all_files_are_within_limit(tmp_path):
    first = tmp_path / "A.pdf"
    second = tmp_path / "B.pdf"
    output_folder = tmp_path / "Equalized"
    _write_pdf(first, 3)
    _write_pdf(second, 5)

    output_paths = equalize_pdfs([first, second], output_folder, 5)

    assert output_paths == []
    assert not output_folder.exists()


def test_equalize_pdf_tree_preserves_subfolders_and_does_not_mix_pages(tmp_path):
    source = tmp_path / "Project"
    first_client = source / "Client A"
    second_client = source / "Client B" / "Mail"
    first_client.mkdir(parents=True)
    second_client.mkdir(parents=True)
    _write_pdf(first_client / "A.pdf", 6)
    _write_pdf(first_client / "B.pdf", 2)
    _write_pdf(second_client / "A.pdf", 7)

    output_root = tmp_path / "Equalized PDFs"
    output_paths = equalize_pdf_tree(source, output_root, 5)

    assert [path.relative_to(output_root) for path in output_paths] == [
        Path("Client A/Equalized_001.pdf"),
        Path("Client A/Equalized_002.pdf"),
        Path("Client B/Mail/Equalized_001.pdf"),
        Path("Client B/Mail/Equalized_002.pdf"),
    ]
    assert [len(PdfReader(path).pages) for path in output_paths] == [5, 3, 5, 2]
    manifest = output_root / "equalization_manifest.csv"
    assert manifest.exists()
    assert len(manifest.read_text(encoding="utf-8").splitlines()) == 16


def test_preview_counts_only_output_for_folders_that_need_work(tmp_path):
    source = tmp_path / "Project"
    needs_work = source / "A"
    already_valid = source / "B"
    needs_work.mkdir(parents=True)
    already_valid.mkdir()
    _write_pdf(needs_work / "large.pdf", 6)
    _write_pdf(already_valid / "small.pdf", 3)

    preview = preview_equalization(source, 5)

    assert preview.source_files == 2
    assert preview.source_pages == 9
    assert preview.files_over_limit == 1
    assert preview.output_files == 2
