"""Persistent user preferences and saved project presets.

The GUI loads this module at startup to restore window size, page-size choice,
page limit, QA mode, and hidden future profile settings. Preferences are stored
as JSON under ``%USERPROFILE%\\.pdf_workflow_assistant``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import QA_MODE_STANDARD, QA_MODES

APP_VERSION = "0.3.0"


@dataclass
class AppPreferences:
    """User-specific GUI settings persisted between application sessions."""
    # These defaults are used the first time the app runs or when preferences
    # are missing/corrupt.
    project_profile: str = "General QA"
    filename_preset: str = "General: letters, numbers, underscores, dashes"
    filename_pattern: str = r"^[A-Za-z0-9_-]+\.pdf$"
    page_size: str = "12 x 18 (Standard Scan Size)"
    max_pages: int = 500
    qa_mode: str = QA_MODE_STANDARD
    geometry: str = "1180x760"


@dataclass
class ProjectPreset:
    """Named group of project settings retained for future profile support."""
    # Project presets save a whole group of controls so recurring projects can
    # reuse the same profile, page size, page limit, and QA mode.
    name: str
    project_profile: str
    filename_preset: str
    filename_pattern: str
    page_size: str
    max_pages: int
    qa_mode: str = QA_MODE_STANDARD


def settings_folder() -> Path:
    """Return the per-user directory used for application configuration."""
    return Path.home() / ".pdf_workflow_assistant"


def load_preferences(path: Path | None = None) -> AppPreferences:
    """Load preferences, falling back to defaults for missing or invalid JSON."""
    source = path or settings_folder() / "preferences.json"
    if not source.exists():
        return AppPreferences()
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        allowed = AppPreferences.__dataclass_fields__
        # Ignore unknown keys so older/newer preference files do not break app
        # startup when fields are added or removed.
        preferences = AppPreferences(**{key: value for key, value in data.items() if key in allowed})
        if preferences.qa_mode not in QA_MODES:
            preferences.qa_mode = QA_MODE_STANDARD
        return preferences
    except (OSError, ValueError, TypeError):
        return AppPreferences()


def save_preferences(preferences: AppPreferences, path: Path | None = None) -> None:
    """Persist application preferences as human-readable JSON."""
    destination = path or settings_folder() / "preferences.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(asdict(preferences), indent=2), encoding="utf-8")


def load_project_presets(path: Path | None = None) -> list[ProjectPreset]:
    """Load saved project presets, returning an empty list on invalid data."""
    source = path or settings_folder() / "project_presets.json"
    if not source.exists():
        return []
    try:
        return [ProjectPreset(**item) for item in json.loads(source.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return []


def save_project_presets(presets: list[ProjectPreset], path: Path | None = None) -> None:
    """Persist project presets as human-readable JSON."""
    destination = path or settings_folder() / "project_presets.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps([asdict(item) for item in presets], indent=2), encoding="utf-8")
