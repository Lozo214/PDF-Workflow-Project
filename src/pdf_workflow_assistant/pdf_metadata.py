"""PDF metadata reader for the Details window.

The GUI calls ``read_pdf_metadata`` when a user chooses See Details. This module
uses ``pypdf`` plus the app's page-size formatting helpers to show document info
metadata and first-page MediaBox/CropBox values.
"""

from __future__ import annotations

from pathlib import Path

from .page_size import box_to_page_size, format_page_size


def read_pdf_metadata(path: Path) -> list[tuple[str, str]]:
    """Read PDF document metadata and basic page box information."""
    # Import locally so metadata viewing is only loaded when the Details window
    # needs it.
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    # These rows are always available even if the PDF has no embedded metadata.
    rows: list[tuple[str, str]] = [
        ("File name", path.name),
        ("Full path", str(path)),
        ("File size", f"{path.stat().st_size:,} bytes"),
        ("PDF pages", f"{len(reader.pages):,}"),
        ("Encrypted", "Yes" if reader.is_encrypted else "No"),
    ]

    # Embedded PDF metadata is optional and usually comes from scanner/PDF tools.
    document_info = reader.metadata
    if document_info:
        for key, value in sorted(document_info.items()):
            label = str(key).lstrip("/")
            rows.append((label, str(value)))
    else:
        rows.append(("Document metadata", "No document info metadata found"))

    # Page boxes help explain page-size and crop-related QA results.
    if reader.pages:
        first_page = reader.pages[0]
        rows.extend(
            [
                ("First page MediaBox", format_page_size(box_to_page_size(first_page.mediabox))),
                ("First page CropBox", format_page_size(box_to_page_size(first_page.cropbox))),
            ]
        )

    return rows
