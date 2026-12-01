"""Fictional entry and previous relationship evidence regressions."""
from fastapi import HTTPException
import pytest
from app.entry_relationship_evidence import entry_relationship_conflicts
from app.study_intake import validate_answers
from tests.test_study_intake import SYNTHETIC_ANSWERS

ENTRY = {
    "immigration.entry.first_date":"2024-01-01",
    "immigration.entry.first_place":"Toronto",
    "immigration.entry.original_purpose":"study",
    "immigration.entry.recent_date":"2025-04-01",
    "immigration.entry.recent_place":"Toronto",
    "immigration.entry.latest_document_number":"FICTIONAL-DOC-01",
}
FORMER = {
    "history.previous_partner.family_name":"Former Fictional",
    "history.previous_partner.given_name":"Example",
    "history.previous_partner.date_of_birth":"2000-02-01",
    "history.previous_partner.relationship_type":"married",
    "history.previous_partner.start_date":"2022-04-01",
    "history.previous_partner.end_date":"2023-05-01",
}


def test_entry_scope_and_chronology():
    assert not entry_relationship_conflicts(ENTRY,"inside_canada")
    assert "inside_only_entry_evidence" in entry_relationship_conflicts(ENTRY,"outside_canada")
    assert "entry_date_order" in entry_relationship_conflicts(
        {**ENTRY,"immigration.entry.recent_date":"2023-01-01"},"inside_canada")
    assert "entry_before_birth" in entry_relationship_conflicts(
        {**ENTRY,"identity.date_of_birth":"2024-02-01"},"inside_canada")
    assert "same_day_entry_place_review" in entry_relationship_conflicts({
        **ENTRY,"immigration.entry.recent_date":"2024-01-01",
        "immigration.entry.recent_place":"Vancouver"},"inside_canada")


def test_former_relationship_date_consistency():
    assert not entry_relationship_conflicts(FORMER)
    assert "former_relationship_date_order" in entry_relationship_conflicts(
        {**FORMER,"history.previous_partner.end_date":"2021-01-01"})
    assert "former_relationship_before_birth" in entry_relationship_conflicts(
        {**FORMER,"history.previous_partner.date_of_birth":"2024-01-01"})
    assert "relationship_period_overlap_review" in entry_relationship_conflicts(
        {**FORMER,"identity.current_partner_start_date":"2023-01-01"})


def test_inside_questionnaire_requires_entries_and_conditional_other():
    base = {**SYNTHETIC_ANSWERS,"planning.filing_location":"inside_canada"}
    with pytest.raises(HTTPException):
        validate_answers(base)
    assert validate_answers({**base,**ENTRY})["immigration.entry.first_place"] == "Toronto"
    with pytest.raises(HTTPException):
        validate_answers({**base,**ENTRY,"immigration.entry.original_purpose":"other"})
    assert validate_answers({**base,**ENTRY,"immigration.entry.original_purpose":"other",
        "immigration.entry.original_purpose_other":"Fictional transit"})["immigration.entry.original_purpose"] == "other"
    with pytest.raises(HTTPException):
        validate_answers({**base,**ENTRY,"planning.filing_location":"outside_canada"})


def test_previous_relationship_declaration_requires_independent_details():
    base = {**SYNTHETIC_ANSWERS,"history.has_previous_relationships":"yes"}
    with pytest.raises(HTTPException):
        validate_answers(base)
    assert validate_answers({**base,**FORMER})["history.previous_partner.relationship_type"] == "married"
    with pytest.raises(HTTPException):
        validate_answers({**base,**FORMER,"history.has_previous_relationships":"no"})
