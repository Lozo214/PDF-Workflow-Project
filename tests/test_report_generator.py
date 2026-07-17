"""Tests for CSV report columns and issue-specific report fields."""

import csv
from pathlib import Path

from pdf_workflow_assistant.models import PdfInspection, QaResult
from pdf_workflow_assistant.report_generator import REPORT_COLUMNS, write_csv_report


def test_report_uses_specific_qa_columns_instead_of_combined_issues(tmp_path):
    report_path = tmp_path / "qa_report.csv"
    root = Path("project")
    inspection = PdfInspection(
        file_path=root / "bad name.pdf",
        root_path=root,
        can_open=True,
        filename_valid=False,
        duplicate_name=True,
        duplicate_content=False,
        client_name_found=False,
        project_profile_issues=["Client folder name not found in document text"],
        issues=["Filename does not match expected pattern"],
    )

    write_csv_report(QaResult(inspections=[inspection], skipped_files=[]), report_path)

    with report_path.open(newline="", encoding="utf-8") as report_file:
        rows = list(csv.DictReader(report_file))

    assert "Issues" not in REPORT_COLUMNS
    assert "Mixed Page Sizes" not in REPORT_COLUMNS
    assert "Possible Filename Misspellings" not in REPORT_COLUMNS
    assert rows[0]["Invalid Filename"] == "True"
    assert rows[0]["Duplicate Name"] == "True"
    assert rows[0]["Client Name Missing"] == "True"
    assert rows[0]["Project Profile Issues"] == "Client folder name not found in document text"
