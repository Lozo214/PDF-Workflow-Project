"""Tests for small user-facing formatting helpers."""

from pdf_workflow_assistant.formatting import format_file_size


def test_format_file_size_uses_readable_units():
    assert format_file_size(512) == "512 B"
    assert format_file_size(2_048) == "2.0 KB"
    assert format_file_size(2_097_152) == "2.0 MB"
    assert format_file_size(3_221_225_472) == "3.0 GB"
