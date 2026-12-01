"""Synthetic address review regression tests, not proof of deliverability."""
import pytest
from app.address_evidence import address_conflicts, plausible_address_component, representative_mailing_matches, REP_FIELDS
from app.imm5476_paid_cicc_poc import FICTIONAL_VALUES
from app.study_intake import validate_answers
from fastapi import HTTPException
from tests.test_study_intake import SYNTHETIC_ANSWERS


def test_canadian_postal_format_and_po_box_distinction():
    values = {"application.mailing.country":"Canada", "application.mailing.region":"Ontario",
              "application.mailing.postal_code":"M5V 0A0", "application.mailing.kind":"street",
              "application.residential_same_as_mailing":"yes"}
    assert not address_conflicts(values, "inside_canada")
    assert "application.mailing.postal_code:canada_format" in address_conflicts(
        {**values, "application.mailing.postal_code":"not_applicable"})
    assert "application.mailing.region:canada_required" in address_conflicts(
        {**values, "application.mailing.region":"not_applicable"})
    assert "application.mailing.country:inside_canada_review" in address_conflicts(
        {**values, "application.mailing.country":"Fictionland"}, "inside_canada")
    assert "po_box_cannot_establish_residential_address" in address_conflicts(
        {**values, "application.mailing.kind":"po_box"})
    assert plausible_address_component("application.mailing.unit", "not_applicable")
    assert not plausible_address_component("application.mailing.city", "not_applicable")
    assert not plausible_address_component("application.residential.street_number", "not_applicable")


def test_intake_requires_conditional_address_details_and_rejects_inactive_branch():
    base = {**SYNTHETIC_ANSWERS, "application.mailing.kind":"street",
            "application.residential_same_as_mailing":"yes"}
    with pytest.raises(HTTPException):
        validate_answers(base)
    complete = {**base, "application.mailing.street_number":"123",
                "application.mailing.street_name":"Fictional Street"}
    assert validate_answers(complete)["application.mailing.kind"] == "street"
    with pytest.raises(HTTPException):
        validate_answers({**complete, "application.mailing.po_box":"42"})
    with pytest.raises(HTTPException):
        validate_answers({**complete, "application.residential.city":"Example City"})
    po_box = {**SYNTHETIC_ANSWERS, "application.mailing.kind":"po_box",
              "application.mailing.po_box":"42","application.residential_same_as_mailing":"yes"}
    with pytest.raises(HTTPException):
        validate_answers(po_box)


def test_representative_mailing_is_compared_field_by_field():
    study = [{"canonical_path":"application.mailing.kind","value":"street",
              "status":"verified_source_value","condition_state":"active"}]
    rep = []
    for key, rep_key in REP_FIELDS.items():
        study.append({"canonical_path":"application.mailing."+key,"value":FICTIONAL_VALUES[rep_key],
                      "status":"verified_source_value","condition_state":"active"})
        rep.append({"key":rep_key,"value":FICTIONAL_VALUES[rep_key],"status":"verified_source_value"})
    assert representative_mailing_matches(study,rep)
    postal = next(f for f in study if f["canonical_path"].endswith("postal_code"))
    postal["value"] = postal["value"].replace(" ","").lower()
    assert representative_mailing_matches(study,rep)
    study[1]["value"] = "999"
    assert not representative_mailing_matches(study,rep)
    study[1]["value"] = FICTIONAL_VALUES["street_no"]
    study[1]["status"] = "unreviewed_evidence"
    assert not representative_mailing_matches(study,rep)
