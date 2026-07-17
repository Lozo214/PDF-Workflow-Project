"""Project-specific QA profile checks.

This module contains future/optional customer-specific rules, especially the
Herron folder-name-versus-OCR-text check. ``workflow.py`` calls it only when
name/profile checks are enabled by ``features.py``.
"""

from __future__ import annotations

import re

from .models import PdfInspection


GENERAL_PROFILE = "General PDF QA"
HERRON_PROFILE = "Herron Project"
PROJECT_PROFILES = [GENERAL_PROFILE, HERRON_PROFILE]


def apply_project_profile(profile_name: str, inspection: PdfInspection) -> None:
    """Apply customer/project-specific QA rules to one PDF inspection."""
    if profile_name == HERRON_PROFILE:
        _apply_herron_profile(inspection)


def _apply_herron_profile(inspection: PdfInspection) -> None:
    """Herron rule: verify the client folder name appears in OCR text."""
    client_name = _client_name_from_folder(inspection)
    if not client_name:
        return

    inspection.expected_client_name = client_name
    if not inspection.extracted_text.strip():
        # The profile depends on extracted text, so Fast Count Only or image-only
        # PDFs cannot produce a confident name check.
        issue = "Client folder name could not be checked because no searchable text was extracted"
        inspection.client_name_found = None
        inspection.project_profile_issues.append(issue)
        inspection.issues.append(issue)
        return

    found = _client_name_found(client_name, inspection.extracted_text)
    inspection.client_name_found = found

    if not found:
        issue = "Client folder name not found in document text"
        inspection.project_profile_issues.append(issue)
        inspection.issues.append(issue)


def _client_name_from_folder(inspection: PdfInspection) -> str:
    """Use the first folder below the root as the expected client name."""
    folder = inspection.folder
    if folder == ".":
        return ""
    return folder.split("\\")[0]


def _client_name_found(client_name: str, text: str) -> bool:
    """Try several practical name formats before warning about a missing name."""
    parts = client_name.split()
    searchable_text = _normalize_text(text)
    if len(parts) < 2:
        return _name_pattern(re.escape(client_name.casefold())).search(searchable_text) is not None

    first = parts[0]
    last = parts[-1]
    middle_parts = parts[1:-1]
    # Match the two most common ways mail and statements print names while
    # allowing an optional middle initial between the first and last name.
    patterns = [
        _first_last_pattern(first, last),
        _last_first_pattern(last, first),
    ]

    if middle_parts:
        middle = r"\s+".join(re.escape(part.casefold()) for part in middle_parts)
        patterns.extend(
            [
                _name_pattern(rf"{re.escape(first.casefold())}\s+{middle}\s+{re.escape(last.casefold())}"),
                _name_pattern(rf"{re.escape(last.casefold())}\s*,\s*{re.escape(first.casefold())}\s+{middle}"),
            ]
        )

    if any(pattern.search(searchable_text) is not None for pattern in patterns):
        return True

    # OCR is often imperfect, so use token-based fallback checks after exact
    # first/last pattern matching fails.
    if _client_name_found_in_nearby_ocr_tokens(first, last, searchable_text):
        return True

    return _enough_name_parts_found(parts, searchable_text)


def _first_last_pattern(first: str, last: str) -> re.Pattern[str]:
    """Match 'First Last' with an optional middle initial."""
    optional_middle = r"(?:\s+[a-z]\.?)?"
    return _name_pattern(rf"{re.escape(first.casefold())}{optional_middle}\s+{re.escape(last.casefold())}")


def _last_first_pattern(last: str, first: str) -> re.Pattern[str]:
    """Match 'Last, First' with an optional middle initial."""
    optional_middle = r"(?:\s+[a-z]\.?)?"
    return _name_pattern(rf"{re.escape(last.casefold())}\s*,\s*{re.escape(first.casefold())}{optional_middle}")


def _name_pattern(pattern: str) -> re.Pattern[str]:
    """Require name matches to sit on word boundaries."""
    return re.compile(rf"(?<!\w){pattern}(?!\w)")


def _client_name_found_in_nearby_ocr_tokens(first: str, last: str, text: str) -> bool:
    """Fallback: allow first and last names to appear near each other in OCR text."""
    tokens = re.findall(r"[a-z]+", text)
    first = first.casefold()
    last = last.casefold()

    for index, token in enumerate(tokens):
        if not _name_token_matches(token, first):
            continue

        nearby_tokens = tokens[index + 1 : index + 4]
        if any(_name_token_matches(nearby_token, last) for nearby_token in nearby_tokens):
            return True

    for index, token in enumerate(tokens):
        if not _name_token_matches(token, last):
            continue

        nearby_tokens = tokens[index + 1 : index + 3]
        if any(_name_token_matches(nearby_token, first) for nearby_token in nearby_tokens):
            return True

    return False


def _enough_name_parts_found(name_parts: list[str], text: str) -> bool:
    """Fallback for three-part names where documents may omit one name part."""
    searchable_parts = [_normalize_name_part(part) for part in name_parts]
    searchable_parts = [part for part in searchable_parts if len(part) > 1]
    if not searchable_parts:
        return False

    tokens = re.findall(r"[a-z]+", text)
    matched_parts = {
        part
        for part in searchable_parts
        if any(_name_token_matches(token, part) for token in tokens)
    }
    required_matches = min(2, len(searchable_parts))
    return len(matched_parts) >= required_matches


def _name_token_matches(token: str, name_part: str) -> bool:
    # OCR sometimes glues nearby text onto a name, such as BAALICIA,
    # MINETTAPO BOX, or StorryCarrie. Allow bounded noise on either side while
    # still requiring the first and last names to appear near each other.
    extra_characters = len(token) - len(name_part)
    return token == name_part or (
        (token.startswith(name_part) and extra_characters <= 8)
        or (token.endswith(name_part) and extra_characters <= 4)
    )


def _normalize_name_part(value: str) -> str:
    """Normalize a name part to letters only for OCR-tolerant matching."""
    return re.sub(r"[^a-z]", "", value.casefold())


def _normalize_text(value: str) -> str:
    """Normalize OCR text for case-insensitive regex matching."""
    return re.sub(r"\s+", " ", value.casefold()).strip()
