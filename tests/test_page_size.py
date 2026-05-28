from pdf_workflow_assistant.page_size import (
    PageSize,
    all_page_size_values,
    classify_page_size,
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


def test_large_format_depends_on_selected_standard_size():
    assert is_larger_than_standard(PageSize(11, 17), "A4")
    assert is_larger_than_standard(PageSize(8.5, 14), "A4")
    assert not is_larger_than_standard(PageSize(8.5, 11), "A4")
    assert not is_larger_than_standard(PageSize(8.5, 14), "Legal")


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

    assert values["A4"] == PageSize(8.27, 11.69)
    assert values["Work Standard"] == PageSize(9, 12)
