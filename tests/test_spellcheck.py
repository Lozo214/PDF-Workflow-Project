"""Tests for the paused filename spellcheck helper."""

from pdf_workflow_assistant.spellcheck import possible_filename_misspellings


def test_possible_filename_misspellings_flags_unknown_words():
    assert possible_filename_misspellings("2026-05-27, Socail Security Benifit Letter.pdf") == ["Socail", "Benifit"]


def test_possible_filename_misspellings_ignores_common_words_and_names():
    assert possible_filename_misspellings("2026-05-27, Social Security Letter Jane.pdf") == []
