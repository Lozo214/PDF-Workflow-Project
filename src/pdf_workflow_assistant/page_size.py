"""Physical page-size and scanner-fit rules.

PDF page boxes are measured in points, so this module converts them to inches
and decides whether a page counts as regular or large. ``pdf_analyzer.py`` uses
these helpers for map/document classification, and the GUI uses the preset
loading functions for the Page Sizes dialog.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


POINTS_PER_INCH = 72
SIZE_TOLERANCE_INCHES = 0.25
STANDARD_SCANNER_BED_LABEL = "12 x 18 (Standard Scan Size)"
STANDARD_SCANNER_FEEDER_MAX_WIDTH = 12
STANDARD_PAGE_SIZES = {
    STANDARD_SCANNER_BED_LABEL: STANDARD_SCANNER_BED_LABEL,
    "A4": "A4",
    "Letter": "Letter",
    "Legal": "Legal",
}


@dataclass(frozen=True)
class PageSize:
    """Physical page size measured in inches."""

    width: float
    height: float

    @property
    def normalized(self) -> "PageSize":
        """Return the size with the smaller dimension first."""
        return PageSize(min(self.width, self.height), max(self.width, self.height))


STANDARD_SCANNER_BED_SIZE = PageSize(12, 18)


STANDARD_PAGE_SIZE_VALUES = {
    STANDARD_SCANNER_BED_LABEL: STANDARD_SCANNER_BED_SIZE,
    "A4": PageSize(8.27, 11.69),
    "Letter": PageSize(8.5, 11),
    "Legal": PageSize(8.5, 14),
}


def default_custom_page_sizes_path() -> Path:
    return Path.home() / ".pdf_workflow_assistant" / "page_size_presets.json"


def load_custom_page_sizes(path: Path | None = None) -> dict[str, PageSize]:
    """Load user-created page-size presets for the Count Pages Larger Than dropdown."""
    preset_path = path or default_custom_page_sizes_path()
    if not preset_path.exists():
        return {}

    with preset_path.open("r", encoding="utf-8") as file:
        raw_sizes = json.load(file)

    custom_sizes: dict[str, PageSize] = {}
    for item in raw_sizes:
        # Ignore invalid entries instead of breaking app startup.
        name = str(item.get("name", "")).strip()
        try:
            width = float(item.get("width", 0))
            height = float(item.get("height", 0))
        except (TypeError, ValueError):
            continue
        if name and width > 0 and height > 0:
            custom_sizes[name] = PageSize(width, height)

    return custom_sizes


def save_custom_page_sizes(page_sizes: dict[str, PageSize], path: Path | None = None) -> None:
    """Save user-created page-size presets as readable JSON."""
    preset_path = path or default_custom_page_sizes_path()
    preset_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [
        {"name": name, "width": size.width, "height": size.height}
        for name, size in sorted(page_sizes.items())
    ]

    with preset_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2)


def all_page_size_values(custom_sizes: dict[str, PageSize] | None = None) -> dict[str, PageSize]:
    """Return built-in page sizes plus any user-created presets."""
    return {**STANDARD_PAGE_SIZE_VALUES, **(custom_sizes or {})}


def points_to_inches(points: float) -> float:
    """PDF page boxes are measured in points; convert them to inches."""
    return points / POINTS_PER_INCH


def box_to_page_size(box) -> PageSize:
    """Convert a PDF page box to inches."""
    width_points = float(box.width)
    height_points = float(box.height)
    return PageSize(points_to_inches(width_points), points_to_inches(height_points))


def classify_page_size(size: PageSize) -> str:
    """Classify common document page sizes."""
    normalized = size.normalized
    if _close_to(normalized, PageSize(8.5, 11)):
        return "Letter"
    if _close_to(normalized, PageSize(8.5, 14)):
        return "Legal"
    if _close_to(normalized, PageSize(11, 17)):
        return "Tabloid"
    if normalized.width > 11 or normalized.height > 17:
        return "Oversized"
    return "Other"


def get_standard_page_size(name: str) -> PageSize:
    """Resolve a dropdown label to a PageSize, falling back to A4."""
    return all_page_size_values(load_custom_page_sizes()).get(name, STANDARD_PAGE_SIZE_VALUES["A4"])


def is_larger_than_standard(size: PageSize, standard_size_name: str = "A4") -> bool:
    """Return whether a page is too large for the selected scanner/page-size limit."""
    # The standard scanner option is special because the feeder can accept long
    # pages as long as the narrow side is 12 inches or less.
    if standard_size_name == STANDARD_SCANNER_BED_LABEL:
        return not fits_standard_scanner(size)

    selected_size = get_standard_page_size(standard_size_name)
    return not fits_page_size(size, selected_size)


def fits_standard_scanner(size: PageSize) -> bool:
    """Return whether a page can be scanned by the standard flatbed or feeder."""
    return fits_standard_scanner_bed(size) or fits_standard_scanner_feeder(size)


def fits_standard_scanner_bed(size: PageSize) -> bool:
    """Return whether a page can fit on a 12 x 18 scanner in either orientation."""
    return fits_page_size(size, STANDARD_SCANNER_BED_SIZE)


def fits_standard_scanner_feeder(size: PageSize) -> bool:
    """Return whether a page can fit through the standard feeder by width."""
    # The feeder can handle custom lengths, so only the smaller dimension matters.
    return size.normalized.width <= STANDARD_SCANNER_FEEDER_MAX_WIDTH


def fits_page_size(size: PageSize, limit: PageSize) -> bool:
    """Return whether a page fits within the selected size in either orientation."""
    normalized_size = size.normalized
    normalized_limit = limit.normalized
    return (
        normalized_size.width <= normalized_limit.width
        and normalized_size.height <= normalized_limit.height
    )


def format_page_size(size: PageSize | None) -> str:
    """Format a page size for the GUI and CSV report."""
    if size is None:
        return ""
    return f"{size.width:.2f} x {size.height:.2f} in"


def sizes_differ(first: PageSize, second: PageSize) -> bool:
    """Return whether two page boxes differ beyond normal PDF rounding noise."""
    return (
        abs(first.width - second.width) > SIZE_TOLERANCE_INCHES
        or abs(first.height - second.height) > SIZE_TOLERANCE_INCHES
    )


def _close_to(actual: PageSize, expected: PageSize) -> bool:
    """Compare page sizes with tolerance for scanning/PDF rounding noise."""
    return (
        abs(actual.width - expected.width) <= SIZE_TOLERANCE_INCHES
        and abs(actual.height - expected.height) <= SIZE_TOLERANCE_INCHES
    )
