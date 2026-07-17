"""CSV report writer for command-line and legacy report workflows.

The GUI currently keeps results visible in the app instead of auto-saving a
report, but the CLI still uses this module to export ``QaResult`` data into an
Excel-friendly CSV with separate columns for each QA field.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .models import PdfInspection, QaResult, SkippedFile


# CSV column order. The GUI currently displays results in-app, but the CLI still
# writes this report and the column names mirror the same QA concepts.
REPORT_COLUMNS = [
    "File Name",
    "Folder",
    "Full Path",
    "Page Count",
    "Over Page Limit",
    "File Size Bytes",
    "Letter Pages",
    "Legal Pages",
    "Large Format Pages",
    "Large Page Numbers",
    "Oversized Pages",
    "Other Page Sizes",
    "Cropped Pages",
    "Largest Page Size",
    "Can Open",
    "Open Error",
    "OCR Check Mode",
    "OCR Check Status",
    "OCR Pages Checked",
    "OCR Check Complete",
    "Searchable Text",
    "Has Non-OCR Pages",
    "Pages With Text",
    "Pages Without Text",
    "Non-OCR Page Numbers",
    "Filename Valid",
    "Invalid Filename",
    "Duplicate Name",
    "Duplicate Content",
    "Expected Client Name",
    "Client Name Found",
    "Client Name Missing",
    "Project Profile Issues",
]

SKIPPED_COLUMNS = [
    "File Name",
    "Folder",
    "Full Path",
    "Extension",
    "Reason",
]


def write_csv_report(result_or_inspections: QaResult | list[PdfInspection], output_path: Path) -> None:
    """Write inspection results to a CSV file that can open in Excel."""
    # Older tests and CLI paths may pass a plain list of PdfInspection objects,
    # while newer app paths pass QaResult so skipped files can be included too.
    if isinstance(result_or_inspections, QaResult):
        inspections = result_or_inspections.inspections
        skipped_files = result_or_inspections.skipped_files
    else:
        inspections = result_or_inspections
        skipped_files = []

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # newline="" prevents extra blank rows on Windows when using csv.writer.
    with output_path.open("w", newline="", encoding="utf-8") as report_file:
        writer = csv.DictWriter(report_file, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for item in inspections:
            # Each PdfInspection becomes one CSV row with one column per issue or
            # metric. This replaced the old combined "Issues" column.
            writer.writerow(
                {
                    "File Name": item.file_name,
                    "Folder": item.folder,
                    "Full Path": item.full_path,
                    "Page Count": item.page_count if item.page_count is not None else "",
                    "Over Page Limit": item.exceeds_page_limit,
                    "File Size Bytes": item.file_size_bytes,
                    "Letter Pages": item.letter_pages,
                    "Legal Pages": item.legal_pages,
                    "Large Format Pages": item.large_format_pages,
                    "Large Page Numbers": item.large_page_numbers_label,
                    "Oversized Pages": item.oversized_pages,
                    "Other Page Sizes": item.other_page_sizes,
                    "Cropped Pages": item.cropped_pages,
                    "Largest Page Size": item.largest_page_size_label,
                    "Can Open": item.can_open,
                    "Open Error": _first_issue_starting_with(item, "Could not open PDF"),
                    "OCR Check Mode": item.ocr_check_mode,
                    "OCR Check Status": item.ocr_check_status_label,
                    "OCR Pages Checked": item.ocr_pages_checked,
                    "OCR Check Complete": item.ocr_check_complete,
                    "Searchable Text": item.searchable_text if item.searchable_text is not None else "",
                    "Has Non-OCR Pages": bool(item.non_ocr_page_numbers),
                    "Pages With Text": item.pages_with_text,
                    "Pages Without Text": item.pages_without_text,
                    "Non-OCR Page Numbers": item.non_ocr_page_numbers_label,
                    "Filename Valid": item.filename_valid,
                    "Invalid Filename": not item.filename_valid,
                    "Duplicate Name": item.duplicate_name,
                    "Duplicate Content": item.duplicate_content,
                    "Expected Client Name": item.expected_client_name,
                    "Client Name Found": item.client_name_found if item.client_name_found is not None else "",
                    "Client Name Missing": item.client_name_found is False,
                    "Project Profile Issues": item.project_profile_issues_label,
                }
            )

        if skipped_files:
            # Put skipped non-PDF files in a separate section after a blank row so
            # the main PDF report stays easy to read in Excel.
            writer.writerow({})
            writer.writerow({"File Name": "Skipped non-PDF files"})
            skipped_writer = csv.DictWriter(report_file, fieldnames=SKIPPED_COLUMNS)
            skipped_writer.writeheader()
            for item in skipped_files:
                skipped_writer.writerow(_skipped_file_row(item))


def _skipped_file_row(item: SkippedFile) -> dict[str, str]:
    """Convert one skipped file into a CSV row."""
    return {
        "File Name": item.file_name,
        "Folder": item.folder,
        "Full Path": item.full_path,
        "Extension": item.extension,
        "Reason": "Skipped: not a PDF",
    }


def _first_issue_starting_with(item: PdfInspection, prefix: str) -> str:
    """Return a specific issue message for a dedicated report column."""
    for issue in item.issues:
        if issue.startswith(prefix):
            return issue
    return ""
