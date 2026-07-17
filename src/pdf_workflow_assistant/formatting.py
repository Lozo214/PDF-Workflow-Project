"""Small formatting helpers shared by GUI, CLI, and reports.

Currently this module formats raw byte counts into readable file-size labels so
the Summary panel and terminal output do not show huge byte values.
"""

from __future__ import annotations


def format_file_size(size_bytes: int) -> str:
    """Format bytes using common binary file-size units."""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(size_bytes)

    # Divide by 1024 until the number is in a readable range. This matches the
    # style users expect from Windows/File Explorer more closely than raw bytes.
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            if size < 10:
                return f"{size:.1f} {unit}"
            return f"{size:.0f} {unit}"
        size /= 1024
