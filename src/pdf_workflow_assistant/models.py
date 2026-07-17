"""Shared dataclasses and constants for QA results.

These models are the common language between ``workflow.py``, ``gui.py``,
``report_generator.py``, and the tests. Each scan produces a ``QaResult`` made
of PDF inspections, photo records, and skipped-file records, which can then be
summarized or displayed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .formatting import format_file_size
from .page_size import PageSize, format_page_size


QA_MODE_FAST = "Fast Count Only"
QA_MODE_STANDARD = "Standard QA"
QA_MODE_DEEP = "Deep OCR Check"
QA_MODES = (QA_MODE_FAST, QA_MODE_STANDARD, QA_MODE_DEEP)


@dataclass
class PdfInspection:
    """All QA data collected for one PDF file.

    The GUI, CSV report, Summary panel, File Structure tab, and Details window
    all read from this object. Keeping the per-file data in one dataclass makes
    it easier to add new columns without changing every layer at once.
    """

    # Source location and basic file status.
    file_path: Path
    root_path: Path
    file_size_bytes: int = 0
    page_count: int | None = None
    exceeds_page_limit: bool = False
    can_open: bool = False

    # OCR/searchability data. Fast mode leaves searchable_text as None because
    # it intentionally does not inspect text.
    ocr_check_mode: str = QA_MODE_DEEP
    ocr_pages_checked: int = 0
    ocr_check_complete: bool = True
    searchable_text: bool | None = None
    extracted_text: str = ""
    pages_with_text: int = 0
    pages_without_text: int = 0
    non_ocr_page_numbers: list[int] = field(default_factory=list)

    # Page-size classification used for Documents/Maps counts and details.
    letter_pages: int = 0
    legal_pages: int = 0
    large_format_pages: int = 0
    large_page_numbers: list[int] = field(default_factory=list)
    oversized_pages: int = 0
    other_page_sizes: int = 0
    cropped_pages: int = 0
    largest_page_size: PageSize | None = None
    mixed_page_sizes: bool = False

    # Future filename/client-name checks. These stay true/empty while the release
    # feature flag hides name-check functionality.
    filename_valid: bool = True
    duplicate_name: bool = False
    duplicate_content: bool = False
    expected_client_name: str = ""
    client_name_found: bool | None = None
    project_profile_issues: list[str] = field(default_factory=list)
    possible_misspellings: list[str] = field(default_factory=list)
    content_hash: str | None = None
    issues: list[str] = field(default_factory=list)

    @property
    def file_name(self) -> str:
        """Filename without folder path, used in tables and reports."""
        return self.file_path.name

    @property
    def folder(self) -> str:
        """Return the containing folder relative to the scanned project root."""
        parent = self.file_path.resolve().parent
        root = self.root_path.resolve()
        if parent == root:
            return "."
        try:
            return str(parent.relative_to(root))
        except ValueError:
            return str(parent)

    @property
    def full_path(self) -> str:
        """Full source path as text for CSV reports."""
        return str(self.file_path)

    @property
    def largest_page_size_label(self) -> str:
        return format_page_size(self.largest_page_size)

    @property
    def file_size_label(self) -> str:
        return format_file_size(self.file_size_bytes)

    @property
    def ocr_check_status_label(self) -> str:
        """User-facing description of how much OCR checking happened."""
        if self.ocr_check_mode == QA_MODE_FAST:
            return "Skipped"
        if self.ocr_check_complete:
            return f"Complete ({self.ocr_pages_checked:,} pages checked)"
        return f"Sampled ({self.ocr_pages_checked:,} pages checked)"

    @property
    def non_ocr_page_numbers_label(self) -> str:
        return ", ".join(str(page_number) for page_number in self.non_ocr_page_numbers)

    @property
    def large_page_numbers_label(self) -> str:
        return ", ".join(str(page_number) for page_number in self.large_page_numbers)

    @property
    def project_profile_issues_label(self) -> str:
        return "; ".join(self.project_profile_issues)

    @property
    def possible_misspellings_label(self) -> str:
        return ", ".join(self.possible_misspellings)


@dataclass
class SkippedFile:
    """A non-PDF/non-photo file found during a folder scan."""

    file_path: Path
    root_path: Path

    @property
    def file_name(self) -> str:
        return self.file_path.name

    @property
    def folder(self) -> str:
        parent = self.file_path.resolve().parent
        root = self.root_path.resolve()
        if parent == root:
            return "."
        try:
            return str(parent.relative_to(root))
        except ValueError:
            return str(parent)

    @property
    def extension(self) -> str:
        return self.file_path.suffix.lower() or "[no extension]"

    @property
    def full_path(self) -> str:
        return str(self.file_path)


PHOTO_EXTENSIONS = {
    ".img", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif",
    ".webp", ".heic", ".heif", ".dng", ".cr2", ".cr3", ".nef", ".arw",
}


@dataclass
class PhotoFile:
    """A recognized image file counted as either a photo or a photo back."""

    file_path: Path
    root_path: Path
    file_size_bytes: int = 0

    @property
    def file_name(self) -> str:
        return self.file_path.name

    @property
    def folder(self) -> str:
        parent = self.file_path.resolve().parent
        root = self.root_path.resolve()
        if parent == root:
            return "."
        try:
            return str(parent.relative_to(root))
        except ValueError:
            return str(parent)

    @property
    def is_back(self) -> bool:
        """Photo backs end with _back and count as Documents, not Photos."""
        return self.file_path.stem.rstrip().lower().endswith("_back")


@dataclass
class QaResult:
    """Complete result of a QA scan before it is summarized for display."""

    inspections: list[PdfInspection]
    skipped_files: list[SkippedFile]
    photo_files: list[PhotoFile] = field(default_factory=list)


@dataclass(frozen=True)
class QaSummary:
    """High-level counts shown to users after a scan completes."""

    total_pdfs: int
    total_pages: int
    files_over_page_limit: int
    total_file_size_bytes: int
    large_format_pages: int
    files_with_large_pages: int
    oversized_pages: int
    cropped_pages: int
    files_with_mixed_page_sizes: int
    pages_with_text: int
    pages_without_text: int
    files_with_non_ocr_pages: int
    files_with_errors: int
    invalid_filenames: int
    duplicate_filenames: int
    duplicate_contents: int
    non_searchable_pdfs: int
    skipped_non_pdf_files: int
    files_with_profile_warnings: int
    files_with_possible_misspellings: int
    total_photos: int
    total_photo_backs: int
