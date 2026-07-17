"""Tests for page-size conversion, scanner-fit rules, and custom presets."""

from pdf_workflow_assistant.page_size import (
    PageSize,
    STANDARD_SCANNER_BED_LABEL,
    all_page_size_values,
    classify_page_size,
    fits_page_size,
    fits_standard_scanner,
    fits_standard_scanner_bed,
    fits_standard_scanner_feeder,
    format_page_size,
    is_larger_than_standard,
    load_custom_page_sizes,
    save_custom_page_sizes,
    sizes_differ,
)


def test_classify_common_page_sizes():
    assert classify_page_size(PageSize(8.5, 11)) == "Letter"
    assert classify_page_size(PageSize(8.5, 14)) == "Legal"
    assert classify_page_size(PageSize(11, 17)) == "Tabloid"
    assert classify_page_size(PageSize(12, 18)) == "Oversized"


def test_large_format_uses_standard_scanner_bed_limit():
    assert not is_larger_than_standard(PageSize(12, 18), STANDARD_SCANNER_BED_LABEL)
    assert not is_larger_than_standard(PageSize(18, 12), STANDARD_SCANNER_BED_LABEL)
    assert is_larger_than_standard(PageSize(13, 17), STANDARD_SCANNER_BED_LABEL)
    assert not is_larger_than_standard(PageSize(18.01, 8.5), STANDARD_SCANNER_BED_LABEL)


def test_standard_scan_size_allows_feeder_length_over_18_inches():
    assert fits_standard_scanner(PageSize(1305.36 / 72, 431.28 / 72))
    assert fits_standard_scanner_feeder(PageSize(18.13, 5.99))
    assert not is_larger_than_standard(PageSize(18.13, 5.99), STANDARD_SCANNER_BED_LABEL)
    assert not is_larger_than_standard(PageSize(5.99, 30), STANDARD_SCANNER_BED_LABEL)
    assert is_larger_than_standard(PageSize(12.01, 30), STANDARD_SCANNER_BED_LABEL)


def test_large_format_still_uses_selected_dropdown_size():
    assert not is_larger_than_standard(PageSize(8.5, 11), "Letter")
    assert is_larger_than_standard(PageSize(8.5, 14), "Letter")


def test_large_format_allows_scan_size_wiggle_room():
    assert not is_larger_than_standard(PageSize(8.51, 11.57), STANDARD_SCANNER_BED_LABEL)
    assert not is_larger_than_standard(PageSize(8.51, 11.90), STANDARD_SCANNER_BED_LABEL)


def test_standard_scanner_bed_fit_is_orientation_aware():
    assert fits_standard_scanner_bed(PageSize(12, 18))
    assert fits_standard_scanner_bed(PageSize(18, 12))
    assert not fits_standard_scanner_bed(PageSize(13, 17))
    assert not fits_standard_scanner_bed(PageSize(12, 18.01))


def test_standard_scanner_feeder_fit_uses_narrow_side():
    assert fits_standard_scanner_feeder(PageSize(5.99, 18.13))
    assert fits_standard_scanner_feeder(PageSize(18.13, 5.99))
    assert fits_standard_scanner_feeder(PageSize(12, 100))
    assert not fits_standard_scanner_feeder(PageSize(12.01, 18))


def test_page_size_fit_uses_selected_limit():
    assert fits_page_size(PageSize(8.5, 11), PageSize(8.5, 11))
    assert fits_page_size(PageSize(11, 8.5), PageSize(8.5, 11))
    assert not fits_page_size(PageSize(8.5, 14), PageSize(8.5, 11))


def test_sizes_differ_ignores_small_rounding_noise():
    assert not sizes_differ(PageSize(8.5, 11), PageSize(8.51, 11.01))
    assert sizes_differ(PageSize(8.5, 11), PageSize(7.5, 10))


def test_format_page_size():
    assert format_page_size(PageSize(8.5, 11)) == "8.50 x 11.00 in"


def test_custom_page_sizes_round_trip(tmp_path):
    path = tmp_path / "page_sizes.json"
    sizes = {"Work Standard": PageSize(9, 12)}

    save_custom_page_sizes(sizes, path)

    assert load_custom_page_sizes(path) == sizes


def test_all_page_size_values_includes_custom_sizes():
    values = all_page_size_values({"Work Standard": PageSize(9, 12)})

    assert values[STANDARD_SCANNER_BED_LABEL] == PageSize(12, 18)
    assert values["A4"] == PageSize(8.27, 11.69)
    assert values["Work Standard"] == PageSize(9, 12)
