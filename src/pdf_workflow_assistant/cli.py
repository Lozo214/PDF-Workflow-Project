"""Command-line interface for PDF Workflow Assistant.

The packaged desktop GUI is the main user experience, but this CLI keeps the
workflow scriptable. It parses arguments with ``argparse``, calls
``workflow.run_qa``, writes a CSV via ``report_generator``, and prints a short
terminal summary.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .formatting import format_file_size
from .filename_validator import DEFAULT_FILENAME_PATTERN
from .models import QA_MODE_DEEP, QA_MODES
from .page_size import STANDARD_PAGE_SIZES, STANDARD_SCANNER_BED_LABEL
from .project_profiles import PROJECT_PROFILES
from .report_generator import write_csv_report
from .workflow import run_qa, summarize


def build_parser() -> argparse.ArgumentParser:
    """Configure the command-line interface and supported user options."""
    # The desktop GUI is the main interface, but keeping a CLI is useful for
    # testing, automation, and CSV-report workflows.
    parser = argparse.ArgumentParser(
        prog="pdf-workflow-assistant",
        description="Scan a PDF file or project folder and generate a QA report.",
    )
    parser.add_argument("target", type=Path, help="PDF file or folder containing PDFs to validate.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports") / "qa_report.csv",
        help="CSV report path. Defaults to reports/qa_report.csv.",
    )
    parser.add_argument(
        "--filename-pattern",
        default=DEFAULT_FILENAME_PATTERN,
        help="Regular expression used to validate PDF filenames.",
    )
    parser.add_argument(
        "--standard-page-size",
        choices=list(STANDARD_PAGE_SIZES),
        default=STANDARD_SCANNER_BED_LABEL,
        help="Scanner size threshold. Pages that do not fit this size are counted as large.",
    )
    parser.add_argument(
        "--project-profile",
        choices=PROJECT_PROFILES,
        default=PROJECT_PROFILES[0],
        help="Project-specific QA profile to apply.",
    )
    parser.add_argument(
        "--qa-mode",
        choices=QA_MODES,
        default=QA_MODE_DEEP,
        help="Controls OCR depth and whether Fast Count Only skips duplicate-content checks.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    target_path = args.target.resolve()

    # Validate user input before starting the scan so errors fail fast with a
    # clear message instead of surfacing later as lower-level filesystem errors.
    if not target_path.exists():
        parser.error(f"Target does not exist: {target_path}")
    if target_path.is_file() and target_path.suffix.lower() != ".pdf":
        parser.error(f"Target file is not a PDF: {target_path}")

    # The CLI stays thin: it parses input, calls the workflow layer, writes the
    # report, and prints a human-readable summary.
    qa_result = run_qa(
        target_path,
        args.filename_pattern,
        args.standard_page_size,
        project_profile=args.project_profile,
        qa_mode=args.qa_mode,
    )
    summary = summarize(qa_result)
    report_path = args.output.resolve()
    write_csv_report(qa_result, report_path)

    # Print a concise terminal summary after the CSV is written.
    print("PDF Workflow QA Summary")
    print("-----------------------")
    print(f"Total PDFs scanned: {summary.total_pdfs}")
    print(f"Total pages: {summary.total_pages:,}")
    print(f"Total file size: {format_file_size(summary.total_file_size_bytes)}")
    print(f"Files with large pages: {summary.files_with_large_pages:,}")
    print(f"Files with non-OCR pages: {summary.files_with_non_ocr_pages:,}")
    print(f"QA mode: {args.qa_mode}")
    print(f"Invalid filenames: {summary.invalid_filenames}")
    print(f"Duplicate filenames: {summary.duplicate_filenames}")
    print(f"Duplicate file contents: {summary.duplicate_contents}")
    print(f"Skipped non-PDF files: {summary.skipped_non_pdf_files}")
    print(f"Project profile warnings: {summary.files_with_profile_warnings}")
    print()
    print(f"Report saved to: {report_path}")

    return 0
