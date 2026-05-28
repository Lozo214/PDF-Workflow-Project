from pypdf import PdfWriter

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
