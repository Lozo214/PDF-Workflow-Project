"""High-level QA orchestration shared by the GUI and CLI.

This module connects file discovery, PDF analysis, duplicate detection, photo
counting, optional project profiles, cancellation, and summary creation. GUI
code calls ``run_qa`` on a background thread and receives a structured
``QaResult`` rather than reading/writing report files directly.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .duplicate_checker import duplicate_hashes, duplicate_names, hash_file
from .filename_validator import DEFAULT_FILENAME_PATTERN, is_valid_filename
from .models import QA_MODE_DEEP, QA_MODE_FAST, PHOTO_EXTENSIONS, PdfInspection, PhotoFile, QaResult, QaSummary, SkippedFile
from .pdf_analyzer import inspect_pdf
from .project_profiles import GENERAL_PROFILE, apply_project_profile
from .scanner import find_non_pdf_files, find_pdf_files


class QaScanCancelled(Exception):
    """Raised with completed rows when a running QA scan is cancelled."""

    def __init__(self, result: QaResult | None = None) -> None:
        super().__init__("QA scan cancelled")
        self.result = result


def run_qa(
    target_path: Path,
    filename_pattern: str = DEFAULT_FILENAME_PATTERN,
    standard_page_size: str = "A4",
    progress_callback: Callable[[int, int, Path], None] | None = None,
    project_profile: str = GENERAL_PROFILE,
    cancel_callback: Callable[[], bool] | None = None,
    max_pages_per_pdf: int = 500,
    enable_name_checks: bool = True,
    qa_mode: str = QA_MODE_DEEP,
) -> QaResult:
    """Run the full QA pipeline for one file or a project folder.

    This function is the handoff point between the GUI/CLI and the lower-level
    PDF/file helpers. It returns structured data instead of writing files so the
    GUI can display results without needing a report file on disk.
    """
    target_path = target_path.resolve()

    # Discovery happens first so progress totals and duplicate checks know the
    # complete input set before individual files are inspected.
    pdf_paths = find_pdf_files(target_path)
    non_pdf_paths = find_non_pdf_files(target_path)
    photo_paths = [path for path in non_pdf_paths if path.suffix.lower() in PHOTO_EXTENSIONS]
    skipped_paths = [path for path in non_pdf_paths if path.suffix.lower() not in PHOTO_EXTENSIONS]
    root_path = target_path if target_path.is_dir() else target_path.parent
    total_files = len(pdf_paths) + len(photo_paths)

    # Duplicate-name detection needs to look at the full file list first. The
    # per-file loop can then mark each affected file as it builds the report row.
    duplicated_names = duplicate_names(pdf_paths) if enable_name_checks else set()
    check_duplicate_content = qa_mode != QA_MODE_FAST
    inspections: list[PdfInspection] = []

    # Main PDF loop: each file becomes one PdfInspection row. A bad PDF records
    # an issue on its own row instead of stopping the whole project scan.
    for index, path in enumerate(pdf_paths, start=1):
        if cancel_callback and cancel_callback():
            raise QaScanCancelled(QaResult(inspections, [], []))

        inspection = inspect_pdf(path, root_path, standard_page_size, qa_mode)
        inspection.exceeds_page_limit = (inspection.page_count or 0) > max_pages_per_pdf
        if inspection.exceeds_page_limit:
            inspection.issues.append(
                f"Page count exceeds limit ({inspection.page_count:,} > {max_pages_per_pdf:,})"
            )

        # Name/profile checks are kept behind a release feature flag so the
        # unfinished future functionality does not affect current packaged scans.
        if enable_name_checks:
            inspection.filename_valid = is_valid_filename(path.name, filename_pattern)
            if not inspection.filename_valid:
                inspection.issues.append("Filename does not match expected pattern")

        if enable_name_checks:
            inspection.duplicate_name = path.name.lower() in duplicated_names
            if inspection.duplicate_name:
                inspection.issues.append("Duplicate filename found")

        if enable_name_checks:
            apply_project_profile(project_profile, inspection)

        # Fast Count Only skips hashing because reading every byte of huge PDFs
        # can be expensive and duplicate-content detection is not needed for counts.
        if check_duplicate_content:
            try:
                inspection.content_hash = hash_file(path)
            except OSError as exc:
                inspection.issues.append(f"Could not hash file: {exc}")

        inspections.append(inspection)
        if progress_callback:
            progress_callback(index, total_files, path)

    if cancel_callback and cancel_callback():
        raise QaScanCancelled(QaResult(inspections, [], []))

    # Duplicate-content detection is a second pass because a file is only known
    # to be duplicated after every file hash has been collected.
    if check_duplicate_content:
        duplicated_hashes = duplicate_hashes([item.content_hash for item in inspections])
        for inspection in inspections:
            inspection.duplicate_content = inspection.content_hash in duplicated_hashes
            if inspection.duplicate_content:
                inspection.issues.append("Duplicate file content found")

    # Photo files do not need PDF parsing. They are counted by filename and
    # extension after PDFs finish so progress still reflects total reviewed files.
    photo_files: list[PhotoFile] = []
    for photo_index, path in enumerate(photo_paths, start=len(pdf_paths) + 1):
        if cancel_callback and cancel_callback():
            raise QaScanCancelled(QaResult(inspections, [], photo_files))
        photo_files.append(PhotoFile(path, root_path, path.stat().st_size))
        if progress_callback:
            progress_callback(photo_index, total_files, path)

    skipped_files = [SkippedFile(file_path=path, root_path=root_path) for path in skipped_paths]
    return QaResult(inspections=inspections, skipped_files=skipped_files, photo_files=photo_files)


def summarize(result_or_inspections: QaResult | list[PdfInspection]) -> QaSummary:
    """Aggregate detailed rows into the Summary panel and CLI counts."""
    if isinstance(result_or_inspections, QaResult):
        inspections = result_or_inspections.inspections
        skipped_files = result_or_inspections.skipped_files
        photo_files = result_or_inspections.photo_files
    else:
        inspections = result_or_inspections
        skipped_files = []
        photo_files = []

    # Keep all summary math in one place so the GUI and CLI cannot drift apart.
    return QaSummary(
        total_pdfs=len(inspections),
        total_pages=sum(item.page_count or 0 for item in inspections),
        files_over_page_limit=sum(1 for item in inspections if item.exceeds_page_limit),
        total_file_size_bytes=(
            sum(item.file_size_bytes for item in inspections)
            + sum(item.file_size_bytes for item in photo_files)
        ),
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
        total_photos=sum(1 for item in photo_files if not item.is_back),
        total_photo_backs=sum(1 for item in photo_files if item.is_back),
    )
