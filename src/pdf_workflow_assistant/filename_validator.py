from __future__ import annotations

import re


DEFAULT_FILENAME_PATTERN = r"^[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*\.pdf$"


def validate_filename_pattern(pattern: str) -> None:
    """Raise re.error if a filename regex pattern is invalid."""
    re.compile(pattern)


def is_valid_filename(file_name: str, pattern: str = DEFAULT_FILENAME_PATTERN) -> bool:
    """Check whether a filename matches the configured delivery naming rule."""
    return re.fullmatch(pattern, file_name) is not None
