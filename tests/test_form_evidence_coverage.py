"""Cross-form internal completeness must be case-scoped and fail closed."""
from uuid import UUID, uuid4

import pytest

from app import form_evidence_coverage as coverage
from app.models import CaseDocument, CaseFact, Membership
from tests.test_imm5476_case_preview import make_case


def endpoint(org, case, code="IMM1294", context="outside_canada"):
    return (f"/api/v1/orgs/{org}/ircc/cases/{case}/forms/{code}/"
            f"evidence-coverage?filing_context={context}")


def add_fact(api, org, case, path, value):
    _, _, factory = api
    doc = uuid4()
    with factory() as db:
        db.add(CaseDocument(
            id=doc, org_id=UUID(org), case_id=UUID(case),
            filename="synthetic-proof.pdf", document_type="passport",
            mime_type="application/pdf", size_bytes=100, sha256="c" * 64,
            storage_key=uuid4().hex, uploaded_by_sub="test-user-a"))
        db.add(CaseFact(
            org_id=UUID(org), case_id=UUID(case), document_id=doc,
            field_path=path, value=value, review_status="verified",
            created_by_sub="test-user-a", reviewed_by_sub="test-user-a"))
        db.commit()
    return doc


def test_empty_case_preview_reports_financing_gaps_and_never_exports(api):
    client, _, _ = api
    org, case, _ = make_case(api, "generic-evidence-missing")
    result = client.get(endpoint(org, case))
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    data = result.json()
    assert data["internal_preview_field_count"] == 105
    assert data["verified_preview_field_count"] == 0
    assert data["missing_preview_field_count"] == 56
    assert data["guided_source_field_count"] == 99
    assert data["entire_official_form_complete"] is False
    assert data["pdf_export_available"] is False
    assert data["submission_supported"] is False
    assert all(field["value"] is None for field in data["fields"])
    assert sum(row["status"] == "unresolved_condition" for row in data["fields"]) == 49


@pytest.mark.parametrize(("code", "context"), [
    ("IMM1294", "outside_canada"), ("IMM5709", "inside_canada"),
])
def test_reviewed_document_scan_and_source_change(code, context, api, monkeypatch):
    client, _, factory = api
    org, case, _ = make_case(api, "generic-evidence-" + code.lower())
    doc = add_fact(api, org, case, "identity.date_of_birth", "2001-06-09")
    url = endpoint(org, case, code, context)
    blocked = client.get(url).json()
    assert blocked["verified_preview_field_count"] == 0
    assert next(x for x in blocked["fields"] if x["canonical_path"] == "identity.date_of_birth")["status"] == "source_scan_not_cleared"
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: {doc: "cleared"})
    safe = client.get(url).json()
    assert safe["verified_preview_field_count"] == 1
    assert safe["snapshot_sha256"] != blocked["snapshot_sha256"]
    with factory() as db:
        fact = db.query(CaseFact).filter(CaseFact.case_id == UUID(case)).one()
        fact.value = "2001-02-30"
        db.commit()
    invalid = client.get(url).json()
    assert invalid["verified_preview_field_count"] == 0
    status = next(x for x in invalid["fields"] if x["canonical_path"] == "identity.date_of_birth")
    assert status["status"] == "invalid_evidence_value"
    assert status["value"] is None
    assert invalid["snapshot_sha256"] != safe["snapshot_sha256"]


def test_wrong_context_missing_registry_and_unassigned_member_denied(api):
    client, who, factory = api
    org, case, _ = make_case(api, "generic-evidence-access")
    assert client.get(endpoint(org, case, "IMM5709", "outside_canada")).status_code == 409
    assert client.get(endpoint(org, case, "IMM9999")).status_code == 404
    with factory() as db:
        db.add(Membership(org_id=UUID(org), subject="unassigned-viewer",
                          role="viewer", is_active=True))
        db.commit()
    who["sub"] = "unassigned-viewer"
    assert client.get(endpoint(org, case)).status_code == 404
    who["sub"] = "outsider"
    assert client.get(endpoint(org, case)).status_code == 404


def test_contradictory_evidence_is_not_silently_selected(api, monkeypatch):
    client, _, factory = api
    org, case, _ = make_case(api, "generic-evidence-contradiction")
    first_doc = add_fact(api, org, case, "identity.family_name", "Sharma")
    second_doc = add_fact(api, org, case, "identity.family_name", "Kapoor")
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {first_doc: "cleared", second_doc: "cleared"})
    data = client.get(endpoint(org, case)).json()
    field = next(x for x in data["fields"] if x["canonical_path"] == "identity.family_name")
    assert field["status"] == "conflicting_evidence"
    assert field["value"] is None
    assert "unresolved_or_unsafe_evidence" in data["blockers"]


@pytest.mark.parametrize(("path", "value", "expected"), [
    ("identity.passport_issue_date", "2024-02-29", "verified_source_value"),
    ("identity.passport_expiry_date", "2024-02-30", "invalid_evidence_value"),
    ("education.program_start_date", "2027-01-15", "verified_source_value"),
    ("education.program_end_date", "not-a-date", "invalid_evidence_value"),
    ("finance.tuition_cad", "12000.00", "verified_source_value"),
    ("finance.available_funds_cad", "-1", "invalid_evidence_value"),
    ("finance.available_funds_cad", "NaN", "invalid_evidence_value"),
    ("finance.tuition_cad", "125.999", "invalid_evidence_value"),
    ("education.dli_number", "O123456789012", "verified_source_value"),
    ("education.dli_number", "bad space", "invalid_evidence_value"),
])
def test_source_guided_fields_never_promote_invalid_values(api, monkeypatch,
                                                           path, value, expected):
    client, _, _ = api
    org, case, _ = make_case(api, "guided-test-" + str(uuid4())[:9])
    doc = add_fact(api, org, case, path, value)
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {doc: "cleared"})
    data = client.get(endpoint(org, case)).json()
    field = next(x for x in data["fields"] if x["canonical_path"] == path)
    assert field["status"] == expected
    assert field["value"] == (value if expected == "verified_source_value" else None)
    assert field["source_url"].startswith("https://www.canada.ca/")
    assert field["source_section"]
    assert data["entire_official_form_complete"] is False
    assert data["pdf_export_available"] is False
    assert data["submission_supported"] is False


def test_source_guided_document_requires_scan_clearance(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "guided-scan")
    doc = add_fact(api, org, case, "finance.tuition_cad", "10000.00")
    blocked = client.get(endpoint(org, case)).json()
    field = next(row for row in blocked["fields"]
                 if row["canonical_path"] == "finance.tuition_cad")
    assert field["status"] == "source_scan_not_cleared"
    assert field["value"] is None
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {doc: "cleared"})
    cleared = client.get(endpoint(org, case)).json()
    row = next(r for r in cleared["fields"]
               if r["canonical_path"] == "finance.tuition_cad")
    assert row["status"] == "verified_source_value"
    assert cleared["snapshot_sha256"] != blocked["snapshot_sha256"]


@pytest.mark.parametrize(("controller", "child"), [
    ("identity.has_other_names", "identity.other_family_name"),
    ("identity.has_national_id", "identity.national_id_number"),
])
def test_guidance_conditions_need_document_verified_parent_and_hide_inactive_evidence(
        api, monkeypatch, controller, child):
    client, _, factory = api
    org, case, _ = make_case(api, "conditional-coverage-" + str(uuid4())[:8])
    child_doc = add_fact(api, org, case, child, "SYNTHETIC")
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {child_doc: "cleared"})
    url = endpoint(org, case)
    unknown = client.get(url).json()
    row = next(x for x in unknown["fields"] if x["canonical_path"] == child)
    assert row["condition_state"] == "unresolved"
    assert row["value"] is None
    assert row["document_ids"] == []
    assert "conditional_applicability_unresolved" in unknown["blockers"]

    controller_doc = add_fact(api, org, case, controller, "no")
    # Even a reviewed but not scan-cleared controller cannot activate or
    # deactivate a branch. Only its documentary proof may do so.
    blocked = client.get(url).json()
    row = next(x for x in blocked["fields"] if x["canonical_path"] == child)
    assert row["condition_state"] == "unresolved"
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {child_doc: "cleared",
                                       controller_doc: "cleared"})
    inactive = client.get(url).json()
    row = next(x for x in inactive["fields"] if x["canonical_path"] == child)
    assert row["condition_state"] == "inactive"
    assert row["status"] == "inactive_condition"
    assert row["value"] is None
    assert row["evidence_ids"] == []

    with factory() as db:
        fact = db.query(CaseFact).filter(
            CaseFact.case_id == UUID(case),
            CaseFact.field_path == controller).one()
        fact.value = "yes"
        db.commit()
    active = client.get(url).json()
    row = next(x for x in active["fields"] if x["canonical_path"] == child)
    assert row["condition_state"] == "active"
    assert row["status"] == "verified_source_value"
    assert row["value"] == "SYNTHETIC"
    assert active["snapshot_sha256"] != inactive["snapshot_sha256"]


def test_unsure_declaration_and_invalid_national_id_date_never_verify(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "guidance-uncertain-date")
    flag_doc = add_fact(api, org, case, "identity.has_national_id", "unsure")
    date_doc = add_fact(api, org, case, "identity.national_id_issue_date", "2025-02-30")
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {flag_doc: "cleared", date_doc: "cleared"})
    data = client.get(endpoint(org, case)).json()
    flag = next(x for x in data["fields"]
                if x["canonical_path"] == "identity.has_national_id")
    date_field = next(x for x in data["fields"]
                      if x["canonical_path"] == "identity.national_id_issue_date")
    assert flag["status"] == "invalid_evidence_value"
    assert date_field["status"] == "unresolved_condition"
    assert date_field["value"] is None
    assert data["entire_official_form_complete"] is False


@pytest.mark.parametrize(("first", "last", "reason"), coverage.CHRONOLOGY_PAIRS)
def test_verified_date_order_conflict(first, last, reason):
    def row(path, value, condition="active", status="verified_source_value"):
        return {"canonical_path": path, "value": value,
                "condition_state": condition, "status": status}
    a = row(first, "2029-01-01")
    b = row(last, "2028-01-01")
    assert coverage.chronology_conflicts([a, b]) == [reason]
    assert coverage.chronology_conflicts([a, row(last, "2029-01-01")]) == []
    assert coverage.chronology_conflicts([a, row(last, "2030-01-01")]) == []
    assert coverage.chronology_conflicts([a, row(last, "2028-01-01", "inactive")]) == []
    assert coverage.chronology_conflicts([a, row(last, "2028-01-01", status="missing_evidence")]) == []
    assert coverage.chronology_conflicts([a]) == []


def test_reviewed_coverage_reports_date_conflict(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "chronology-conflict")
    issued = add_fact(api, org, case, "identity.passport_issue_date", "2030-01-01")
    expires = add_fact(api, org, case, "identity.passport_expiry_date", "2029-01-01")
    monkeypatch.setattr(coverage, "scan_status_by_document",
                        lambda *args: {issued: "cleared", expires: "cleared"})
    data = client.get(endpoint(org, case)).json()
    assert data["chronology_conflicts"] == ["passport_date_order"]
    assert "inconsistent_verified_date_order" in data["blockers"]
    assert data["verified_internal_subset"] is False
    assert data["pdf_export_available"] is False


@pytest.mark.parametrize("payer,expected", [
    ("other", "active"), ("parents", "inactive"), ("myself", "inactive"),
    ("unsure", "unresolved"), ("unknown", "unresolved"),
])
def test_sponsor_details_are_conditionally_visible_only_with_verified_payer(api, monkeypatch, payer, expected):
    client, _, _ = api
    org, case, _ = make_case(api, "payer-" + uuid4().hex[:12])
    payer_doc = add_fact(api, org, case, "finance.expenses_paid_by", payer)
    details_doc = add_fact(api, org, case, "finance.expenses_payer_details", "Fictional sponsor")
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: {
        payer_doc: "cleared", details_doc: "cleared"})
    data = client.get(endpoint(org, case)).json()
    row = next(f for f in data["fields"] if f["canonical_path"] == "finance.expenses_payer_details")
    assert row["condition_state"] == expected
    assert row["value"] == ("Fictional sponsor" if expected == "active" else None)
    assert bool(row["document_ids"]) == (expected == "active")


@pytest.mark.parametrize("path", ["finance.room_board_cad", "finance.other_costs_cad"])
@pytest.mark.parametrize("value,valid", [("0", True), ("13500.25", True), ("-1", False), ("NaN", False), ("1.001", False)])
def test_financing_amount_syntax_is_review_only(path, value, valid):
    state = coverage.validate_guided_value(path, {
        "status": "verified_source_value", "value": value,
        "evidence_ids": ["fictional"], "document_ids": ["fictional"], "source_hashes": ["fictional"]})
    assert (state["status"] == "verified_source_value") == valid
    if not valid:
        assert state["value"] is None
        assert state["document_ids"] == []


@pytest.mark.parametrize("code,context", [("IMM1294","outside_canada"),("IMM5709","inside_canada")])
def test_refusal_scope_and_conflicting_hidden_background_details(api, monkeypatch, code, context):
    client, _, factory = api
    org, case, _ = make_case(api, "background-" + uuid4().hex[:10])
    old = add_fact(api, org, case, "history.prior_refusal", "no")
    new = add_fact(api, org, case, "background.refused_denied_removed", "no")
    detail = add_fact(api, org, case, "background.refused_denied_removed_details", "Fictional case explanation")
    scans = {old: "cleared", detail: "cleared"}
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: scans)
    url = endpoint(org, case, code, context)
    data = client.get(url).json()
    fields = {f["canonical_path"]: f for f in data["fields"]}
    assert fields["background.refused_denied_removed"]["status"] == "source_scan_not_cleared"
    assert fields["background.refused_denied_removed_details"]["status"] == "unresolved_condition"
    scans[new] = "cleared"
    with factory() as db:
        db.query(CaseFact).filter(CaseFact.document_id == old).one().value = "yes"
        db.commit()
    data = client.get(url).json()
    assert "legacy_refusal_declaration_conflict" in data["blockers"]
    assert "negative_declaration_details_conflict" in data["blockers"]
    fields = {f["canonical_path"]: f for f in data["fields"]}
    assert fields["background.refused_denied_removed_details"]["value"] is None
    assert fields["background.refused_denied_removed_details"]["document_ids"] == []
    assert "Fictional case explanation" not in str(data)
    with factory() as db:
        db.query(CaseFact).filter(CaseFact.document_id == new).one().value = "yes"
        db.commit()
    data = client.get(url).json()
    assert "legacy_refusal_declaration_conflict" not in data["blockers"]
    assert "negative_declaration_details_conflict" not in data["blockers"]
    fields = {f["canonical_path"]: f for f in data["fields"]}
    assert fields["background.refused_denied_removed_details"]["value"] == "Fictional case explanation"
    assert not data["entire_official_form_complete"]
    assert not data["submission_supported"]


@pytest.mark.parametrize("path", [
    "background.unauthorized_stay_study_work", "background.refused_denied_removed",
    "background.previous_canadian_application", "background.criminal_offence",
    "background.military_security_service", "background.violent_organization_association",
    "background.ill_treatment_or_desecration",
])
def test_background_declarations_require_unambiguous_reviewed_yes_no(path):
    for value in ("yes", "no", "unsure", "unknown"):
        result = coverage.validate_guided_value(path, {
            "status": "verified_source_value", "value": value,
            "evidence_ids": ["fixture"], "document_ids": ["fixture"], "source_hashes": ["fixture"]})
        assert (result["status"] == "verified_source_value") == (value in ("yes", "no"))
        if value not in ("yes", "no"):
            assert result["value"] is None and not result["evidence_ids"]


@pytest.mark.parametrize("value,valid", [("2024-02",True),("2024-2",False),("2024-13",False),("2024-02-01",False),("0000-01",False)])
def test_prior_education_month_requires_canonical_valid_month(value, valid):
    result = coverage.validate_guided_value("education.highest_prior_start_month", {
        "status": "verified_source_value", "value": value, "evidence_ids": ["fixture"],
        "document_ids": ["fixture"], "source_hashes": ["fixture"]})
    assert (result["status"] == "verified_source_value") == valid


def test_prior_education_chronology_and_conditional_conflict(api, monkeypatch):
    client, _, factory = api
    org, case, _ = make_case(api, "education-month-order")
    flag = add_fact(api, org, case, "education.has_postsecondary", "yes")
    start = add_fact(api, org, case, "education.highest_prior_start_month", "2024-09")
    end = add_fact(api, org, case, "education.highest_prior_end_month", "2023-06")
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: {
        flag: "cleared", start: "cleared", end: "cleared"})
    url = endpoint(org, case)
    result = client.get(url).json()
    assert "prior_education_month_order" in result["chronology_conflicts"]
    assert not result["verified_internal_subset"]
    with factory() as db:
        db.query(CaseFact).filter(CaseFact.document_id == flag).one().value = "no"
        db.commit()
    result = client.get(url).json()
    assert "negative_declaration_details_conflict" in result["blockers"]
    assert "2024-09" not in str(result)
    assert not result["verified_internal_subset"]


@pytest.mark.parametrize("path,value,valid", [
    ("application.correspondence_email", "fixture@example.test", True),
    ("application.correspondence_email", "fixture@invalid", False),
    ("application.correspondence_email", "bad address@example.test", False),
    ("application.primary_phone_number", "+14165550100", True),
    ("application.primary_phone_number", "123", False),
    ("application.primary_phone_number", "abcd123456", False),
    ("application.primary_phone_region", "unsure", False),
    ("application.primary_phone_type", "cellular", True),
    ("language.communication", "both", True),
    ("language.communication", "unsure", False),
    ("identity.us_pr_card_expiry_date", "2031-02-29", False),
])
def test_personal_contact_format_is_not_eligibility_validation(path,value,valid):
    state = coverage.validate_guided_value(path, {
        "status": "verified_source_value", "value": value,
        "evidence_ids": ["fixture"], "document_ids": ["fixture"], "source_hashes": ["fixture"]})
    assert (state["status"] == "verified_source_value") == valid


def test_negative_contact_declaration_cannot_hide_active_email_evidence(api, monkeypatch):
    client, _, factory = api
    org, case, _ = make_case(api, "contact-negative-conflict")
    flag = add_fact(api, org, case, "application.has_correspondence_email", "no")
    email = add_fact(api, org, case, "application.correspondence_email", "fixture@example.test")
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: {
        flag:"cleared",email:"cleared"})
    result = client.get(endpoint(org,case)).json()
    assert "negative_declaration_details_conflict" in result["blockers"]
    assert "fixture@example.test" not in str(result)
    assert not result["verified_internal_subset"]


def test_same_address_branch_hides_live_residential_evidence_and_blocks_review(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "address-conditional-conflict")
    flag = add_fact(api, org, case, "application.residential_same_as_mailing", "yes")
    city = add_fact(api, org, case, "application.residential.city", "Synthetic private city")
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: {flag:"cleared",city:"cleared"})
    result = client.get(endpoint(org,case)).json()
    assert "address_evidence_conflict" in result["blockers"]
    assert "inactive_address_evidence_conflict" in result["address_conflicts"]
    assert "Synthetic private city" not in str(result)
    assert not result["verified_internal_subset"]


@pytest.mark.parametrize("parent", ["background.tb_history_or_contact",
                                  "background.health_services_beyond_medication"])
@pytest.mark.parametrize("code,context", [("IMM1294","outside_canada"),("IMM5709","inside_canada")])
def test_health_details_only_visible_after_verified_affirmative_declaration(api, monkeypatch, parent, code, context):
    client, _, factory = api
    org, case, _ = make_case(api, "health-" + uuid4().hex[:12])
    detail = parent + "_details"
    declaration = add_fact(api, org, case, parent, "yes")
    supporting = add_fact(api, org, case, detail, "Fictional follow-up evidence")
    scans = {supporting: "cleared"}
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: scans)
    def report():
        response = client.get(endpoint(org, case, code, context))
        assert response.status_code == 200, response.text
        assert response.headers["Cache-Control"] == "no-store"
        data = response.json()
        return data, next(f for f in data["fields"] if f["canonical_path"] == detail)
    data, field = report()
    assert field["status"] == "unresolved_condition"
    assert field["value"] is None and not field["document_ids"]
    assert "Fictional follow-up evidence" not in str(data)
    scans[declaration] = "cleared"
    data, field = report()
    assert field["status"] == "verified_source_value"
    assert field["value"] == "Fictional follow-up evidence"
    assert data["entire_official_form_complete"] is False
    assert data["submission_supported"] is False
    with factory() as db:
        db.query(CaseFact).filter(CaseFact.document_id == declaration).one().value = "no"
        db.commit()
    data, field = report()
    assert "negative_declaration_details_conflict" in data["blockers"]
    assert not data["verified_internal_subset"]
    assert field["status"] == "inactive_condition" and field["value"] is None
    assert "Fictional follow-up evidence" not in str(data)
    with factory() as db:
        db.query(CaseFact).filter(CaseFact.document_id == declaration).one().value = "unsure"
        db.commit()
    data, field = report()
    assert field["status"] == "unresolved_condition"
    assert not data["verified_internal_subset"]


def test_restoration_dates_are_hidden_but_live_evidence_blocks_review(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "restoration-evidence")
    values = {"immigration.current_country":"Canada","immigration.current_status":"other",
              "immigration.current_status_other":"Out of status, restoration",
              "immigration.current_status_dates_applicable":"no",
              "immigration.current_status_from":"2024-01-01"}
    scans = {add_fact(api, org, case, path, value):"cleared" for path,value in values.items()}
    monkeypatch.setattr(coverage, "scan_status_by_document", lambda *args: scans)
    result = client.get(endpoint(org,case,"IMM5709","inside_canada")).json()
    assert "civil_status_evidence_conflict" in result["blockers"]
    assert "inactive_civil_status_evidence" in result["civil_status_conflicts"]
    row = next(f for f in result["fields"] if f["canonical_path"] == "immigration.current_status_from")
    assert row["status"] == "inactive_condition"
    assert row["value"] is None and not row["document_ids"]
    assert not result["verified_internal_subset"]
    assert not result["submission_supported"]


def test_former_partner_and_inside_entry_evidence_cannot_silently_leak(api, monkeypatch):
    client, _, _ = api
    org, case, _ = make_case(api, "entry-former-conditional")
    values = {"history.has_previous_relationships":"no",
              "history.previous_partner.family_name":"Fictional hidden name",
              "immigration.entry.first_date":"2024-01-01",
              "immigration.entry.recent_date":"2023-01-01"}
    scans = {add_fact(api, org, case, path, value):"cleared" for path,value in values.items()}
    monkeypatch.setattr(coverage,"scan_status_by_document",lambda *args: scans)
    outside = client.get(endpoint(org,case)).json()
    assert "negative_declaration_details_conflict" in outside["blockers"]
    assert "inside_only_entry_evidence" in outside["entry_relationship_conflicts"]
    assert "Fictional hidden name" not in str(outside)
    assert not any(f["canonical_path"].startswith("immigration.entry.") for f in outside["fields"])
    inside = client.get(endpoint(org,case,"IMM5709","inside_canada")).json()
    assert "entry_date_order" in inside["entry_relationship_conflicts"]
    assert not inside["verified_internal_subset"]
    assert not inside["submission_supported"]
