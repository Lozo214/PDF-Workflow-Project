"""Filename rule presets and custom filename-rule persistence.

The current release hides filename validation, but the saved-rule infrastructure
remains here for future name-check work. The GUI reads built-in presets from this
module and stores custom presets as JSON in the user's settings folder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .filename_validator import DEFAULT_FILENAME_PATTERN


@dataclass(frozen=True)
class FilenamePreset:
    """A named filename validation rule users can choose in the GUI."""

    name: str
    pattern: str


FILENAME_PRESETS = [
    # General is the default starter rule. Herron remains available for future
    # name-check work even though name checks are hidden in the current release.
    FilenamePreset("General: letters, numbers, underscores, dashes", DEFAULT_FILENAME_PATTERN),
    FilenamePreset("Herron Project", r"^\d{4}-\d{2}-\d{2}, [A-Za-z0-9 &._'()-]+\.pdf$"),
]


def default_custom_presets_path() -> Path:
    """Return the local file used for saved custom filename rules."""
    return Path.home() / ".pdf_workflow_assistant" / "filename_presets.json"


def load_custom_presets(path: Path | None = None) -> list[FilenamePreset]:
    """Load user-created filename presets from disk."""
    preset_path = path or default_custom_presets_path()
    if not preset_path.exists():
        return []

    with preset_path.open("r", encoding="utf-8") as file:
        raw_presets = json.load(file)

    presets: list[FilenamePreset] = []
    for item in raw_presets:
        # Skip malformed saved entries rather than failing to open the app.
        name = str(item.get("name", "")).strip()
        pattern = str(item.get("pattern", "")).strip()
        if name and pattern:
            presets.append(FilenamePreset(name, pattern))

    return presets


def save_custom_presets(presets: list[FilenamePreset], path: Path | None = None) -> None:
    """Persist user-created filename presets to disk."""
    preset_path = path or default_custom_presets_path()
    preset_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [{"name": preset.name, "pattern": preset.pattern} for preset in presets]

    with preset_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2)


def preset_names(presets: list[FilenamePreset]) -> set[str]:
    """Return preset names normalized for duplicate-name checks."""
    return {preset.name.lower() for preset in presets}
