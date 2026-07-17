"""Tests for duplicate filename and duplicate-content helpers."""

from pathlib import Path

from pdf_workflow_assistant.duplicate_checker import duplicate_hashes, duplicate_names


def test_duplicate_names_are_case_insensitive():
    paths = [
        Path("Box1/Record_001.pdf"),
        Path("Box2/record_001.pdf"),
        Path("Box2/Record_002.pdf"),
    ]

    assert duplicate_names(paths) == {"record_001.pdf"}


def test_duplicate_hashes_ignore_missing_values():
    hashes = ["abc", None, "def", "abc", None]

    assert duplicate_hashes(hashes) == {"abc"}
