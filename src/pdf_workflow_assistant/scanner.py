"""Recursive file discovery for QA scans.

``workflow.py`` uses this module to find PDFs and non-PDF files for both
single-file and folder scans. Generated ``Equalized PDFs`` folders are skipped so
the app does not reprocess its own output.
"""

from __future__ import annotations

from pathlib import Path

GENERATED_FOLDER_NAMES = {"equalized pdfs"}


def _is_generated_output(path: Path, root: Path) -> bool:
    """Return whether a file lives inside an app-generated output folder."""
    try:
        folders = path.relative_to(root).parts[:-1]
    except ValueError:
        return False
    return any(folder.lower() in GENERATED_FOLDER_NAMES for folder in folders)


def find_pdf_files(target_path: Path) -> list[Path]:
    """Return PDFs from a single file or from all folders below a directory."""
    target_path = target_path.resolve()

    # Single-file scans are allowed so the user can QA one PDF at a time.
    if target_path.is_file():
        if target_path.suffix.lower() == ".pdf":
            return [target_path]
        return []

    # Folder scans recurse and sort paths for predictable reports/tree output.
    return sorted(
        (path for path in target_path.rglob("*") if path.is_file() and path.suffix.lower() == ".pdf" and not _is_generated_output(path, target_path)),
        key=lambda path: str(path).lower(),
    )


def find_non_pdf_files(target_path: Path) -> list[Path]:
    """Return non-PDF files found under a directory target."""
    target_path = target_path.resolve()

    # For a single selected photo/image, return it here so workflow.run_qa can
    # classify it as a Photo or Photo Back.
    if target_path.is_file():
        return [] if target_path.suffix.lower() == ".pdf" else [target_path]

    return sorted(
        (path for path in target_path.rglob("*") if path.is_file() and path.suffix.lower() != ".pdf" and not _is_generated_output(path, target_path)),
        key=lambda path: str(path).lower(),
    )
