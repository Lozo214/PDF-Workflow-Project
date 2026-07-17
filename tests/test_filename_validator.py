"""Tests for filename regex validation helpers."""

import pytest

from pdf_workflow_assistant.filename_validator import is_valid_filename, validate_filename_pattern


def test_default_pattern_accepts_simple_delivery_names():
    assert is_valid_filename("Client_Box1_File001.pdf")
    assert is_valid_filename("Client-Box1-File001.pdf")


def test_default_pattern_rejects_spaces_and_copy_suffixes():
    assert not is_valid_filename("scan 001.pdf")
    assert not is_valid_filename("Document(1).pdf")


def test_custom_pattern_can_match_project_specific_rules():
    pattern = r"^Herron_Box\d+_File\d+\.pdf$"
    assert is_valid_filename("Herron_Box12_File003.pdf", pattern)
    assert not is_valid_filename("Other_Box12_File003.pdf", pattern)


def test_validate_filename_pattern_accepts_valid_regex():
    validate_filename_pattern(r"^\d{4}-\d{2}-\d{2}, [A-Za-z0-9 _-]+\.pdf$")


def test_validate_filename_pattern_rejects_invalid_regex():
    with pytest.raises(Exception):
        validate_filename_pattern(r"([")
