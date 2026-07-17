"""Tests for metadata shown in the PDF Details window."""

from pypdf import PdfWriter

from pdf_workflow_assistant.pdf_metadata import read_pdf_metadata


def test_read_pdf_metadata_includes_document_info(tmp_path):
    pdf_path = tmp_path / "metadata_sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_metadata({"/Title": "Metadata Sample", "/Creator": "pytest"})

    with pdf_path.open("wb") as file:
        writer.write(file)

    rows = dict(read_pdf_metadata(pdf_path))

    assert rows["File name"] == "metadata_sample.pdf"
    assert rows["PDF pages"] == "1"
    assert rows["Title"] == "Metadata Sample"
    assert rows["Creator"] == "pytest"
    assert rows["First page MediaBox"] == "8.50 x 11.00 in"
