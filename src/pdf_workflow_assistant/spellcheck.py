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
    stem = Path(file_name).stem
    words = re.findall(r"[A-Za-z]{3,}", stem)
    misspellings: list[str] = []

    for word in words:
        normalized = word.casefold()
        if normalized in COMMON_FILENAME_WORDS or normalized in COMMON_NAMES:
            continue
        if _looks_like_name_or_acronym(word):
            continue
        misspellings.append(word)

    return misspellings


def _looks_like_name_or_acronym(word: str) -> bool:
    return word.isupper()
