"""Synthetic civil-status consistency, never an eligibility assessment."""
import pytest
from app.civil_status_evidence import civil_status_conflicts, RESTORATION_TEXT
from app.study_intake import validate_answers
from fastapi import HTTPException
from tests.test_study_intake import SYNTHETIC_ANSWERS


@pytest.mark.parametrize("marital,partner,error", [
    ("married","no","current_partner_required"),
    ("common_law","no","current_partner_required"),
    ("single","yes","current_partner_applicability_conflict"),
    ("divorced","yes","current_partner_applicability_conflict"),
])
def test_marital_applicability(marital, partner, error):
    assert error in civil_status_conflicts({
        "identity.marital_status":marital,
        "identity.current_partner_details_applicable":partner})


def test_restoration_specific_status_and_date_rules():
    base = {"immigration.current_country":"Canada", "immigration.current_status":"other",
            "immigration.current_status_other":RESTORATION_TEXT,
            "immigration.current_status_dates_applicable":"no"}
    assert not civil_status_conflicts(base, "inside_canada")
    assert "restoration_outside_canada_conflict" in civil_status_conflicts(base, "outside_canada")
    assert "restoration_status_dates_must_be_blank" in civil_status_conflicts({
        **base,"immigration.current_status_dates_applicable":"yes"}, "inside_canada")
    assert "current_status_dates_required" in civil_status_conflicts({
        **base,"immigration.current_status":"student"}, "inside_canada")
    assert "inside_canada_status_outside_subset" in civil_status_conflicts({
        **base,"immigration.current_status":"citizen"}, "inside_canada")
    assert "current_status_date_order" in civil_status_conflicts({
        "immigration.current_status_from":"2026-10-01",
        "immigration.current_status_to":"2025-10-01"})
    assert "single_previous_relationship_conflict" in civil_status_conflicts({
        "identity.marital_status":"single", "history.has_previous_relationships":"yes"})


def test_questionnaire_married_and_restoration_branches():
    married = {**SYNTHETIC_ANSWERS, "identity.marital_status":"married",
               "identity.current_partner_details_applicable":"yes"}
    with pytest.raises(HTTPException):
        validate_answers(married)
    married.update({"identity.current_partner_start_date":"2024-01-01",
                    "identity.current_partner_family_name":"Fictional",
                    "identity.current_partner_given_name":"Example"})
    assert validate_answers(married)["identity.marital_status"] == "married"
    with pytest.raises(HTTPException):
        validate_answers({**married,"identity.marital_status":"single"})
    restoration = {**SYNTHETIC_ANSWERS,"planning.filing_location":"inside_canada",
                   "immigration.current_country":"Canada","immigration.current_status":"other",
                   "immigration.current_status_other":RESTORATION_TEXT,
                   "immigration.current_status_dates_applicable":"no"}
    from tests.test_entry_relationship_evidence import ENTRY
    restoration.update(ENTRY)
    assert validate_answers(restoration)["immigration.current_status_other"] == RESTORATION_TEXT
    with pytest.raises(HTTPException):
        validate_answers({**restoration,"immigration.current_status_from":"2024-01-01"})
    with pytest.raises(HTTPException):
        validate_answers({**restoration,"planning.filing_location":"outside_canada"})
