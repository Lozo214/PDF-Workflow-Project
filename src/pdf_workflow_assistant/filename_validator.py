"""Filename regex validation helpers.

This module is used by the filename-rule dialog and future filename checks. It
keeps regex compilation and full-filename matching separate from the GUI so
rules can be tested without tkinter.
"""

from __future__ import annotations

import re


DEFAULT_FILENAME_PATTERN = r"^[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*\.pdf$"


def validate_filename_pattern(pattern: str) -> None:
    """Raise re.error if a filename regex pattern is invalid."""
    # The GUI uses this before saving a custom rule so bad regex is caught early.
    re.compile(pattern)


def is_valid_filename(file_name: str, pattern: str = DEFAULT_FILENAME_PATTERN) -> bool:
    """Check whether a filename matches the configured delivery naming rule."""
    # fullmatch requires the entire filename to follow the rule, not just part of it.
    return re.fullmatch(pattern, file_name) is not None
