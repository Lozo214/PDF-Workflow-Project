from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .duplicate_checker import duplicate_hashes, duplicate_names, hash_file
from .filename_validator import DEFAULT_FILENAME_PATTERN, is_valid_filename
from .models import PdfInspection, QaResult, QaSummary, SkippedFile
from .pdf_analyzer import inspect_pdf
from .project_profiles import GENERAL_PROFILE, apply_project_profile
from .scanner import find_non_pdf_files, find_pdf_files


def run_qa(
    target_path: Path,
    filename_pattern: str = DEFAULT_FILENAME_PATTERN,
    standard_page_size: str = "A4",
    progress_callback: Callable[[int, int, Path], None] | None = None,
    project_profile: str = GENERAL_PROFILE,
) -> QaResult:
    """Run every QA check for a PDF file or project folder."""
    target_path = target_path.resolve()
    pdf_paths = find_pdf_files(target_path)
    skipped_paths = find_non_pdf_files(target_path)
    root_path = target_path if target_path.is_dir() else target_path.parent
    total_files = len(pdf_paths)

    # Duplicate-name detection needs to look at the full file list first. The
    # per-file loop can then mark each affected file as it builds the report row.
    duplicated_names = duplicate_names(pdf_paths)
    inspections: list[PdfInspection] = []

    for index, path in enumerate(pdf_paths, start=1):
        inspection = inspect_pdf(path, root_path, standard_page_size)
        inspection.filename_valid = is_valid_filename(path.name, filename_pattern)
        if not inspection.filename_valid:
            inspection.issues.append("Filename does not match expected pattern")

        inspection.duplicate_name = path.name.lower() in duplicated_names
        if inspection.duplicate_name:
            inspection.issues.append("Duplicate filename found")

        apply_project_profile(project_profile, inspection)

        try:
            inspection.content_hash = hash_file(path)
        except OSError as exc:
            inspection.issues.append(f"Could not hash file: {exc}")

        inspections.append(inspection)
        if progress_callback:
            progress_callback(index, total_files, path)

    # Duplicate-content detection is a second pass because a file is only known
    # to be duplicated after every file hash has been collected.
    duplicated_hashes = duplicate_hashes([item.content_hash for item in inspections])
    for inspection in inspections:
        inspection.duplicate_content = inspection.content_hash in duplicated_hashes
        if inspection.duplicate_content:
            inspection.issues.append("Duplicate file content found")

    skipped_files = [SkippedFile(file_path=path, root_path=root_path) for path in skipped_paths]
    return QaResult(inspections=inspections, skipped_files=skipped_files)


def summarize(result_or_inspections: QaResult | list[PdfInspection]) -> QaSummary:
    """Aggregate detailed inspection rows into the counts shown in the CLI."""
    if isinstance(result_or_inspections, QaResult):
        inspections = result_or_inspections.inspections
        skipped_files = result_or_inspections.skipped_files
    else:
        inspections = result_or_inspections
        skipped_files = []

    return QaSummary(
        total_pdfs=len(inspections),
        total_pages=sum(item.page_count or 0 for item in inspections),
        total_file_size_bytes=sum(item.file_size_bytes for item in inspections),
        large_format_pages=sum(item.large_format_pages for item in inspections),
        files_with_large_pages=sum(1 for item in inspections if item.large_format_pages),
        oversized_pages=sum(item.oversized_pages for item in inspections),
        cropped_pages=sum(item.cropped_pages for item in inspections),
        files_with_mixed_page_sizes=0,
        pages_with_text=sum(item.pages_with_text for item in inspections),
        pages_without_text=sum(item.pages_without_text for item in inspections),
        files_with_non_ocr_pages=sum(1 for item in inspections if item.pages_without_text),
        files_with_errors=sum(1 for item in inspections if not item.can_open),
        invalid_filenames=sum(1 for item in inspections if not item.filename_valid),
        duplicate_filenames=sum(1 for item in inspections if item.duplicate_name),
        duplicate_contents=sum(1 for item in inspections if item.duplicate_content),
        non_searchable_pdfs=sum(1 for item in inspections if item.searchable_text is False),
        skipped_non_pdf_files=len(skipped_files),
        files_with_profile_warnings=sum(1 for item in inspections if item.project_profile_issues),
        files_with_possible_misspellings=0,
    )
