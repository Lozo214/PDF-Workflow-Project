"""Tests for optional project-profile name matching rules."""

from pathlib import Path

from pdf_workflow_assistant.models import PdfInspection
from pdf_workflow_assistant.project_profiles import HERRON_PROFILE, apply_project_profile


def test_herron_profile_flags_missing_client_name():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="Dear Robert Jones, this is a bank notice.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.expected_client_name == "Jane Smith"
    assert inspection.client_name_found is False
    assert inspection.project_profile_issues == ["Client folder name not found in document text"]


def test_herron_profile_reports_when_text_is_not_available_to_check():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.expected_client_name == "Jane Smith"
    assert inspection.client_name_found is None
    assert inspection.project_profile_issues == [
        "Client folder name could not be checked because no searchable text was extracted"
    ]


def test_herron_profile_accepts_client_name_in_text():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="Dear Jane Smith, this is a bank notice.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_middle_initial_between_first_and_last():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="Dear Jane A. Smith, this is a bank notice.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_last_name_comma_first_name():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="Account holder: Smith, Jane",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_does_not_accept_last_name_only():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Jane Smith" / "2026-05-27, Bank Notice.pdf",
        root_path=root,
        extracted_text="This notice was prepared by Smith Benefits Group.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is False
    assert inspection.project_profile_issues == ["Client folder name not found in document text"]


def test_herron_profile_accepts_two_name_parts_found_in_separate_locations():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Gene Storry" / "2026-05-27, Invoice.pdf",
        root_path=root,
        extracted_text="Prepared for Gene. Account details continued later for Storry.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_any_two_parts_of_three_part_folder_name():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Julio Rueda Garcia" / "2026-05-27, Benefits Notice.pdf",
        root_path=root,
        extracted_text="Dear Julio Garcia, please review this notice.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_still_rejects_one_part_of_three_part_folder_name():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Julio Rueda Garcia" / "2026-05-27, Benefits Notice.pdf",
        root_path=root,
        extracted_text="The Garcia family plan is enclosed.",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is False
    assert inspection.project_profile_issues == ["Client folder name not found in document text"]


def test_herron_profile_accepts_name_glued_to_address_text_by_ocr():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Alicia Minetta" / "2026-05-27, Plan Reminder.pdf",
        root_path=root,
        extracted_text="ALICIA MINETTAPO BOX 43326 TUCSON AZ 85733",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_middle_initial_with_glued_address_text():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Alicia Minetta" / "2026-05-27, Plan Reminder.pdf",
        root_path=root,
        extracted_text="ALICIA D MINETTAPO BOX 43326 TUCSON AZ 85733",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_name_with_ocr_prefix_noise():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Alicia Minetta" / "2026-05-27, Plan Reminder.pdf",
        root_path=root,
        extracted_text="2244 BAALICIA D MINETTAPO BOX 43326 TUCSON AZ 85733",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []


def test_herron_profile_accepts_last_name_with_ocr_suffix_noise():
    root = Path("Herron Project")
    inspection = PdfInspection(
        file_path=root / "Gene Storry" / "2026-05-27, Invoice.pdf",
        root_path=root,
        extracted_text="GIC Gene E. StorryCarrie Rednour Service",
    )

    apply_project_profile(HERRON_PROFILE, inspection)

    assert inspection.client_name_found is True
    assert inspection.project_profile_issues == []
