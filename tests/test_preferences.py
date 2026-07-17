"""Tests for persisted GUI preferences and saved project presets."""

from pdf_workflow_assistant.preferences import (
    AppPreferences,
    ProjectPreset,
    load_preferences,
    load_project_presets,
    save_preferences,
    save_project_presets,
)


def test_preferences_round_trip(tmp_path):
    path = tmp_path / "preferences.json"
    expected = AppPreferences(max_pages=750, geometry="1200x800")
    save_preferences(expected, path)
    assert load_preferences(path) == expected


def test_project_presets_round_trip(tmp_path):
    path = tmp_path / "presets.json"
    expected = [ProjectPreset("Legal Mail", "General QA", "General", "pattern", "Letter", 500)]
    save_project_presets(expected, path)
    assert load_project_presets(path) == expected
