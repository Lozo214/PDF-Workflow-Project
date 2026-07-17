"""Experimental filename spellcheck helpers.

This paused future feature uses small in-code dictionaries to flag unfamiliar
filename words. It is intentionally separate from the active workflow until a
more robust spelling strategy is chosen.
"""

from __future__ import annotations

import re
from pathlib import Path


COMMON_FILENAME_WORDS = {
    "account",
    "america",
    "bank",
    "benefit",
    "benefits",
    "bill",
    "care",
    "client",
    "document",
    "documents",
    "estate",
    "financial",
    "from",
    "health",
    "insurance",
    "invoice",
    "letter",
    "mail",
    "medical",
    "medicare",
    "notice",
    "payment",
    "record",
    "records",
    "report",
    "security",
    "social",
    "statement",
    "tax",
}

COMMON_NAMES = {
    "jane",
    "john",
    "robert",
    "mary",
    "michael",
    "william",
    "david",
    "james",
}


def possible_filename_misspellings(file_name: str) -> list[str]:
    """Return filename words that are not in the small project dictionary.

    This is paused future functionality. It is intentionally simple and is not a
    replacement for a full spellchecking library or project-specific dictionary.
    """
    stem = Path(file_name).stem
    words = re.findall(r"[A-Za-z]{3,}", stem)
    misspellings: list[str] = []

    for word in words:
        normalized = word.casefold()
        # Known words and common names should not be flagged.
        if normalized in COMMON_FILENAME_WORDS or normalized in COMMON_NAMES:
            continue
        # All-caps words often represent acronyms such as AHCCCS.
        if _looks_like_name_or_acronym(word):
            continue
        misspellings.append(word)

    return misspellings


def _looks_like_name_or_acronym(word: str) -> bool:
    """Treat all-uppercase tokens as acronyms instead of misspellings."""
    return word.isupper()
