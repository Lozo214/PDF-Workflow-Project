"""Tests for filename preset loading, saving, and duplicate-name helpers."""

from pdf_workflow_assistant.config import FILENAME_PRESETS, FilenamePreset, load_custom_presets, preset_names, save_custom_presets
from pdf_workflow_assistant.filename_validator import is_valid_filename


def test_custom_presets_round_trip(tmp_path):
    path = tmp_path / "filename_presets.json"
    presets = [FilenamePreset("Client A", r"^ClientA_\d+\.pdf$")]

    save_custom_presets(presets, path)

    assert load_custom_presets(path) == presets


def test_load_custom_presets_returns_empty_list_for_missing_file(tmp_path):
    assert load_custom_presets(tmp_path / "missing.json") == []


def test_preset_names_are_case_insensitive():
    presets = [FilenamePreset("Client A", "pattern")]

    assert preset_names(presets) == {"client a"}


def test_herron_project_preset_matches_date_comma_description():
    preset = next(item for item in FILENAME_PRESETS if item.name == "Herron Project")

    assert is_valid_filename("2026-05-27, Social Security Benefit Letter.pdf", preset.pattern)
    assert is_valid_filename("2026-05-27, Bank of America Statement.pdf", preset.pattern)
    assert is_valid_filename("2026-05-27, Doctor's Office Invoice.pdf", preset.pattern)
    assert not is_valid_filename("05-27-2026, Social Security Benefit Letter.pdf", preset.pattern)
    assert not is_valid_filename("2026-05-27 Social Security Benefit Letter.pdf", preset.pattern)
    assert not is_valid_filename("Social Security Benefit Letter.pdf", preset.pattern)
