"""Cross-module fictional study-permit journeys, never a filing acceptance test.

Uses the real HTTP routes and persisted scan records; only the external
malware-scanner verdict is simulated. No real clients, government submission
or commercial PDF engine. Exercises both study-permit filing contexts.
"""
from uuid import UUID

from cryptography.fernet import Fernet
import pytest

from app import portal, application_package
from app.form_manifest import MANIFESTS
from app.imm5476_case_preview import CANONICAL_FIELDS
from app.imm5476_paid_cicc_poc import FICTIONAL_VALUES
from app.malware_scan import ScanVerdict
from app.settings import get_settings
from app.study_intake import QUESTION_BY_PATH
from tests.test_application_package import start, link, review
from tests.test_portal import case_with_email, invite, claim
from tests.test_study_intake import _submit, SYNTHETIC_ANSWERS


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


@pytest.mark.parametrize("context,code", [
    ("outside_canada", "IMM1294"), ("inside_canada", "IMM5709"),
])
def test_fictional_study_journey(api, monkeypatch, tmp_path, context, code):
    client, who, _ = api
    cfg = get_settings()
    monkeypatch.setattr(cfg, "uploads_enabled", True)
    monkeypatch.setattr(cfg, "document_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(cfg, "document_storage_root", str(tmp_path))

    org, case = case_with_email(api, "journey-" + code.lower())
    staff = dict(who)
    root = f"/api/v1/orgs/{org}/cases/{case}"
    client_root = f"/api/v1/client/cases/{case}"
    pkg = ok(start(client, root + "/package", context=context), 201)
    assert [x["code"] for x in pkg["forms"]] == [code, "IMM5476"]
    client_id = next(c["client_id"] for c in ok(client.get(f"/api/v1/orgs/{org}/cases"))
                     if c["id"] == case)

    study = {
        "identity.marital_status": "single",
        "identity.current_partner_details_applicable": "no",
        "immigration.current_country": "Fictionland",
        "immigration.current_status": "citizen",
        "immigration.current_status_dates_applicable": "yes",
        "immigration.current_status_from": "2001-06-09",
        "immigration.current_status_to": "2026-11-30",
        "background.tb_history_or_contact": "no",
        "background.health_services_beyond_medication": "no",
        "application.mailing.kind": "street",
        "application.mailing.street_number": "123",
        "application.mailing.street_name": "Example Street",
        "application.mailing.unit": "100",
        "application.mailing.city": "Toronto",
        "application.mailing.country": "Canada",
        "application.mailing.region": "Ontario",
        "application.mailing.postal_code": "M5V 0A0",
        "application.residential_same_as_mailing": "yes",
        "identity.birth_city": "Example City",
        "identity.birth_country": "Fictionland",
        "identity.has_valid_us_pr_card": "no",
        "language.native": "English",
        "language.communication": "english",
        "language.has_designated_test": "no",
        "application.has_correspondence_email": "yes",
        "application.correspondence_email": "anita@example.test",
        "application.has_primary_phone": "yes",
        "application.primary_phone_region": "canada_us",
        "application.primary_phone_type": "cellular",
        "application.primary_phone_number": "+14165550100",
        "identity.given_name": FICTIONAL_VALUES["applicant_given"],
        "identity.family_name": FICTIONAL_VALUES["applicant_family"],
        "identity.date_of_birth": FICTIONAL_VALUES["applicant_dob"],
        "identity.citizenship": "Fictionland",
        "identity.passport_number": "FICTIONAL-PASSPORT",
        "identity.passport_issuing_country": "Fictionland",
        "identity.passport_issue_date": "2021-01-01",
        "identity.passport_expiry_date": "2031-01-01",
        "education.institution": "Fictional College",
        "education.study_level": "Bachelor's degree",
        "education.study_field": "Engineering",
        "education.school_province": "Ontario",
        "education.school_city": "Toronto",
        "education.school_address": "100 Fictional Avenue",
        "education.has_postsecondary": "no",
        "education.dli_number": "O123456789012",
        "education.program_start_date": "2027-09-01",
        "education.program_end_date": "2029-06-01",
        "finance.tuition_cad": "15000.00",
        "finance.room_board_cad": "12000.00",
        "finance.other_costs_cad": "1000.00",
        "finance.expenses_paid_by": "other" if context == "outside_canada" else "parents",
        "finance.available_funds_cad": "30000.00",
        "background.unauthorized_stay_study_work": "no",
        "background.refused_denied_removed": "no",
        "background.previous_canadian_application": "no",
        "background.criminal_offence": "no",
        "background.military_security_service": "no",
        "background.violent_organization_association": "no",
        "background.ill_treatment_or_desecration": "no",
        "identity.has_other_names": "no",
        "identity.has_national_id": "no",
        "history.has_previous_relationships": "no",
        "history.has_foreign_residences": "no",
    }
    if context == "inside_canada":
        study["background.tb_history_or_contact"] = "yes"
        study["background.tb_history_or_contact_details"] = "Entirely fictional exposure declaration; no real person or medical history."
    if context == "inside_canada":
        study.update({"immigration.current_country":"Canada", "immigration.current_status":"other",
                      "immigration.current_status_other":"Out of status, restoration",
                      "immigration.current_status_dates_applicable":"no"})
        study.pop("immigration.current_status_from")
        study.pop("immigration.current_status_to")
    if context == "inside_canada":
        study.update({"identity.marital_status":"divorced", "history.has_previous_relationships":"yes",
            "history.previous_partner.family_name": "Former Fictional",
            "history.previous_partner.given_name": "Example",
            "history.previous_partner.date_of_birth": "2000-02-01",
            "history.previous_partner.relationship_type": "married",
            "history.previous_partner.start_date": "2022-04-01",
            "history.previous_partner.end_date": "2023-05-01",
            "immigration.entry.first_date": "2024-01-01",
            "immigration.entry.first_place": "Toronto",
            "immigration.entry.original_purpose": "study",
            "immigration.entry.recent_date": "2025-04-01",
            "immigration.entry.recent_place": "Toronto",
            "immigration.entry.latest_document_number": "FICTIONAL-DOC-01",
        })
    study["application.correspondence_email"] = FICTIONAL_VALUES["representative_email"]
    for key, rep_key in {"street_number":"street_no","street_name":"street_name","unit":"unit","city":"city","country":"country","region":"province","postal_code":"postal_code"}.items():
        study["application.mailing." + key] = FICTIONAL_VALUES[rep_key]
    if context == "inside_canada":
        study["application.residential_same_as_mailing"] = "no"
        study.update({
            "application.residential.street_number": "55",
            "application.residential.street_name": "Fictional Avenue",
            "application.residential.unit": "not_applicable",
            "application.residential.city": "Example City",
            "application.residential.country": "Canada",
            "application.residential.region": "Ontario",
            "application.residential.postal_code": "M5V 1A1",
        })
    if context == "outside_canada":
        study.update({"identity.has_valid_us_pr_card": "yes",
                      "identity.us_pr_card_number": "FICTIONAL-CARD",
                      "identity.us_pr_card_expiry_date": "2031-01-01"})
        study["finance.expenses_payer_details"] = "Fictional scholarship sponsor"
    if context == "inside_canada":
        study["education.has_postsecondary"] = "yes"
        study.update({
            "education.highest_prior_start_month": "2019-09",
            "education.highest_prior_end_month": "2023-06",
            "education.highest_prior_field": "Engineering",
            "education.highest_prior_institution": "Fictional University",
            "education.highest_prior_city": "Example City",
            "education.highest_prior_country": "Fictionland",
            "education.highest_prior_province": "Example Province",
        })
        study["background.previous_canadian_application"] = "yes"
        study["background.previous_canadian_application_details"] = "Fictional study permit application in 2024"
    rep = {path: FICTIONAL_VALUES[key] for key, path in CANONICAL_FIELDS.items()}
    rep.update({"representation.operation": "appoint",
                "representation.representative_type": "paid_cicc"})
    evidence = {**study, **rep}
    assert set(study) <= {f.canonical_path for s in MANIFESTS[code].sections for f in s.fields}
    family = {"relationship": "child", "given_name": "Fictional",
              "family_name": "Example"}
    employment = {"start_date": "2023-01-01", "employer": "Fictional Employer",
                  "position": "Tester", "country": "Fictionland",
                  "employment_status": "employed"}

    # Public API upload and encrypted storage, not direct database seeding.
    req = ok(client.post(root + "/portal/requests", json={
        "title": "Fictional evidence worksheet", "document_type": "other",
        "instructions": "Synthetic test values exclusively"}), 201)
    invitation = invite(client, org, case)
    ok(claim(client, who, invitation["invite_token"], sub="journey-" + code.lower() + "-client"))
    answers = {**SYNTHETIC_ANSWERS, **{k: study[k] for k in SYNTHETIC_ANSWERS if k in study}}
    answers.update({key: value for key, value in study.items() if key in QUESTION_BY_PATH})
    answers["planning.filing_location"] = context
    submitted = ok(_submit(client, case, fields=answers), 201)
    former_proposal = None
    if context == "inside_canada":
        from tests.test_repeatable_intake import _send
        former = {k.removeprefix("history.previous_partner."): v for k,v in study.items()
                  if k.startswith("history.previous_partner.")}
        former_proposal = ok(_send(client, client_root + "/repeatables", "previous_relationship", former), 201)
    worksheet = ("FICTIONAL EVIDENCE ONLY\n" + "\n".join(
        f"{k}: {v}" for k, v in sorted(evidence.items())) +
        "\n" + str(family) + "\n" + str(employment)).encode()
    upload = ok(client.post(client_root + f"/requests/{req['id']}/upload",
                            files={"file": ("fictional-evidence.txt", worksheet, "text/plain")}), 201)
    assert upload["scan_status"] == "quarantined"
    assert client.get(root + "/form-preparation/preview").status_code == 404
    who.update(staff)
    doc = upload["document_id"]
    assert client.get(root + f"/documents/{doc}/download").status_code == 423
    decisions = root + f"/study-intake/{submitted['id']}/answers"
    assert client.post(decisions + "/identity.given_name/decide", json={
        "decision": "accept", "document_id": doc}).status_code == 423
    before = ok(client.get(root + "/form-preparation/preview"))
    assert not before["verified_subset_complete"]
    monkeypatch.setattr(portal, "scan_bytes", lambda raw: ScanVerdict(
        status="cleared", engine="fictional-test-scanner"))
    scanned = ok(client.post(root + f"/portal/submissions/{upload['id']}/scan"))
    assert scanned["scan_status"] == "cleared"

    # Even a scan-cleared linked answer remains pending until separately reviewed.
    accepted = ok(client.post(decisions + "/identity.given_name/decide",
                              json={"decision": "accept", "document_id": doc}), 201)
    assert accepted["fact_status"] == "pending"
    assert accepted["source_document_id"] == doc
    pending = next(f for f in ok(client.get(root + "/facts"))
                   if f["id"] == accepted["created_fact_id"])
    assert pending["document_id"] == doc and pending["review_status"] == "pending"
    for path in answers:
        if path != "identity.given_name":
            ok(client.post(decisions + f"/{path}/decide", json={"decision": "dismiss"}), 201)

    def verify(fid):
        result = ok(client.post(root + f"/facts/{fid}/review", json={"status": "verified"}))
        assert result["review_status"] == "verified"

    def add(path, value):
        fact = ok(client.post(root + "/facts", json={
            "field_path": path, "value": value, "document_id": doc}), 201)
        assert fact["review_status"] == "pending"
        verify(fact["id"])
        return fact["id"]

    verify(accepted["created_fact_id"])
    # A rejected historical suggestion is retained for audit, not counted
    # as competing evidence. This previously blocked the manifest resolver.
    historical = ok(client.post(root + "/facts", json={
        "field_path": "identity.given_name", "value": study["identity.given_name"]}), 201)
    ok(client.post(root + f"/facts/{historical['id']}/review", json={"status": "rejected"}))
    for path, value in evidence.items():
        if path != "identity.given_name":
            add(path, value)

    family_row = ok(client.post(f"/api/v1/orgs/{org}/clients/{client_id}/family",
                                json=family), 201)
    history_root = f"/api/v1/orgs/{org}/clients/{client_id}/histories"
    employment_row = ok(client.post(history_root + "/employment",
                                    json={"details": employment}), 201)
    blocked = ok(client.get(root + "/form-preparation/preview"))
    assert "repeat_collection_review_unresolved" in blocked["blockers"]
    for key in family:
        fact = ok(client.post(root + f"/family/{family_row['id']}/fields/{key}/evidence",
                              json={"document_id": doc}), 201)
        verify(fact["fact_id"])
    for key, value in employment.items():
        add(f"history.employment.r_{UUID(employment_row['id']).hex}.{key}", value)
    if context == "inside_canada":
        education = {
            "start_date": "2019-09-01", "end_date": "2023-06-30",
            "institution": study["education.highest_prior_institution"],
            "country": study["education.highest_prior_country"],
            "program": "Fictional Bachelor of Engineering",
            "field_of_study": study["education.highest_prior_field"],
            "city": study["education.highest_prior_city"],
            "region": study["education.highest_prior_province"],
        }
        education_row = ok(client.post(history_root + "/education",
                                       json={"details": education}), 201)
        for key, value in education.items():
            add(f"history.education.r_{UUID(education_row['id']).hex}.{key}", value)
    if former_proposal:
        former_record = ok(client.post(root + f"/repeatables/{former_proposal['id']}/decide",
                                       json={"decision":"accept"}), 201)["created_record_id"]
        for key in former:
            pending = ok(client.post(root + f"/repeatables/master-records/{former_record}/fields/{key}/evidence",
                                     json={"document_id":doc,"expected_record_version":1}), 201)
            verify(pending["fact_id"])
    reviews = ok(client.get(root + "/repeat-collection-review"))["collections"]
    for row in reviews:
        add(row["review_fact_path"], row["collection_sha256"])
    assert all(r["reviewed_internal_collection"] for r in
               ok(client.get(root + "/repeat-collection-review"))["collections"])

    prep = root + "/form-preparation"
    if context == "inside_canada":
        education_review = ok(client.get(prep + "/preview"))["education_reconciliation"]
        assert "highest_prior_education_selection_unverified" in education_review["blockers"]
        choice = next(x for x in education_review["choices"] if x["record_id"] == education_row["id"])
        add(education_review["selection_fact_path"], choice["value"])
    if former_proposal:
        supplemental_review = ok(client.get(prep + "/preview"))["supplemental_reconciliation"]
        assert "previous_relationship_selection_unverified" in supplemental_review["blockers"]
        choice = next(x for x in supplemental_review["choices"] if x["record_id"] == former_record)
        add(supplemental_review["selection_fact_path"], choice["value"])
    study_preview = ok(client.get(prep + "/preview"))
    assert study_preview["verified_subset_complete"], study_preview["blockers"]
    if former_proposal:
        assert study_preview["supplemental_reconciliation"]["reviewed_internal_selection"]
        assert study_preview["supplemental_reconciliation"]["selected_record_id"] == former_record
    if context == "inside_canada":
        assert study_preview["education_reconciliation"]["reviewed_internal_selection"]
        assert study_preview["education_reconciliation"]["selected_record_id"] == education_row["id"]
    assert study_preview["manifest_field_count"] == (105 if context == "outside_canada" else 112)
    assert study_preview["manifest_verified_field_count"] == (67 if context == "outside_canada" else 91)
    prior_education = next(f for f in study_preview["manifest_fields"] if f["canonical_path"] == "education.highest_prior_start_month")
    assert prior_education["condition_state"] == ("active" if context == "inside_canada" else "inactive")
    previous = next(f for f in study_preview["manifest_fields"] if f["canonical_path"] == "background.previous_canadian_application_details")
    assert previous["condition_state"] == ("active" if context == "inside_canada" else "inactive")
    sponsor = next(f for f in study_preview["manifest_fields"] if f["canonical_path"] == "finance.expenses_payer_details")
    assert sponsor["condition_state"] == ("active" if context == "outside_canada" else "inactive")
    study_packet = ok(client.post(prep + "/packets", json={
        "expected_sha256": study_preview["snapshot_sha256"],
        "acknowledge_internal_subset_only": True}), 201)
    assert not study_packet["submission_supported"]
    assert study_packet["manifest_fields"] == study_preview["manifest_fields"]

    rep_root = root + "/ircc/IMM5476"
    rep_preview = ok(client.get(rep_root + "/preparation"))
    assert rep_preview["internal_data_bridge_ready"], rep_preview["blockers"]
    rep_packet = ok(client.post(rep_root + "/packets", json={
        "expected_sha256": rep_preview["snapshot_sha256"],
        "acknowledge_internal_only": True}), 201)
    assert rep_packet["verified_scenario_choices"]
    assert not rep_packet["submission_supported"]
    assert not ok(client.get(root + "/package"))["submission_supported"]

    # The form packets alone cannot approve the recorded package.
    gate_url = root + "/package/internal-review"
    gate = ok(client.get(gate_url))["current"]
    assert not gate["internal_checkpoint_ready"]
    assert any(b.startswith("form_copy_review_required:") for b in gate["blockers"])
    def checkpoint(sha):
        return client.post(gate_url, json={"expected_sha256": sha,
            "acknowledge_review_only": True, "independently_reviewed_current_sources": True})
    assert checkpoint(gate["snapshot_sha256"]).status_code == 409

    # Use actual encrypted uploads for all supporting documents and mock form
    # copies. Only the external scanner is simulated; no actual IRCC PDF.
    docs_to_review = {}
    for key, dtype in (("passport", "passport"), ("financial_support", "proof_of_funds"),
                       ("letter_of_acceptance", "letter_of_acceptance"), (code, "ircc_form"),
                       ("IMM5476", "ircc_form")):
        request = ok(client.post(root + "/portal/requests", json={
            "title": "Fictional " + key, "document_type": dtype}), 201)
        who.update(sub="journey-" + code.lower() + "-client",
                   email="sample.person@example.test", email_verified=True)
        data = ("%PDF-1.4\\nFictional " + key + "\\n%%EOF\\n").encode()
        submission = ok(client.post(client_root + f"/requests/{request['id']}/upload",
            files={"file": ("fictional-" + key + ".pdf", data, "application/pdf")}), 201)
        who.update(staff)
        ok(client.post(root + f"/portal/submissions/{submission['id']}/scan"))
        docs_to_review[key] = submission["document_id"]
    monkeypatch.setattr(application_package, "scan_bytes", lambda raw: ScanVerdict(
        status="cleared", engine="fictional-test-scanner"))
    for form in (code, "IMM5476"):
        linked = ok(link(client, root + "/package", form, docs_to_review[form]), 201)
        ok(review(client, root + "/package", linked["copy_id"]))
    for key, decision in (("letter_of_acceptance", "required"), ("pal_tal", "not_applicable")):
        ok(client.post(root + f"/requirements/{key}/applicability", json={
            "decision": decision, "reason": "Fictional reviewer confirmed the synthetic scenario only.",
            "confirmed_current_source": True, "expected_revision": 0}), 201)
    for key in ("passport", "financial_support", "letter_of_acceptance"):
        ok(client.post(root + f"/requirements/{key}/documents/review", json={
            "document_id": docs_to_review[key], "decision": "accepted",
            "reason": "Fictional reviewer inspected synthetic evidence only.",
            "inspected_original_document": True}), 201)
    gate = ok(client.get(gate_url))["current"]
    assert gate["internal_checkpoint_ready"], gate["blockers"]
    # A different verified correspondence email must not silently redirect
    # communications when the representative form has been selected.
    from app.models import CaseFact
    with api[2]() as db:
        f = db.query(CaseFact).filter(CaseFact.case_id == UUID(case),
            CaseFact.field_path == "application.correspondence_email",
            CaseFact.review_status == "verified").one()
        original_email = f.value
        f.value = "wrong-destination@example.test"
        db.commit()
    conflict = ok(client.get(gate_url))["current"]
    assert "representative_correspondence_email_unresolved" in conflict["blockers"]
    assert not conflict["internal_checkpoint_ready"]
    with api[2]() as db:
        f = db.query(CaseFact).filter(CaseFact.case_id == UUID(case),
            CaseFact.field_path == "application.correspondence_email",
            CaseFact.review_status == "verified").one()
        f.value = original_email
        db.commit()
    gate = ok(client.get(gate_url))["current"]
    assert gate["internal_checkpoint_ready"], gate["blockers"]

    assert gate["submission_supported"] is False
    saved = ok(checkpoint(gate["snapshot_sha256"]), 201)
    assert saved["is_current"] and not saved["submission_supported"]
    assert checkpoint(gate["snapshot_sha256"]).status_code == 409
    assert gate["blob_integrity_checked"]
    with api[2]() as db:
        f = db.query(CaseFact).filter(CaseFact.case_id == UUID(case),
            CaseFact.field_path == "application.mailing.street_number",
            CaseFact.review_status == "verified").one()
        original_street = f.value
        f.value = "999"
        db.commit()
    mismatch = ok(client.get(gate_url))
    assert "representative_mailing_address_unresolved" in mismatch["current"]["blockers"]
    assert not mismatch["history"][0]["is_current"]
    with api[2]() as db:
        f = db.query(CaseFact).filter(CaseFact.case_id == UUID(case),
            CaseFact.field_path == "application.mailing.street_number",
            CaseFact.review_status == "verified").one()
        f.value = original_street
        db.commit()
    assert ok(client.get(gate_url))["history"][0]["is_current"]

    # An encrypted file can disappear or be replaced while the DB still
    # contains exactly the original metadata. The historical receipt must
    # then be stale, and the same snapshot cannot be recaptured.
    from app.models import CaseDocument
    with api[2]() as db:
        storage_key = db.get(CaseDocument, UUID(doc)).storage_key
    source_file = tmp_path / storage_key
    original = source_file.read_bytes()
    source_file.write_bytes(Fernet(cfg.document_encryption_key.encode()).encrypt(b"changed fictional bytes"))
    changed = ok(client.get(gate_url))
    assert "document_bytes_changed:" + doc in changed["current"]["blockers"]
    assert not changed["history"][0]["is_current"]
    assert checkpoint(gate["snapshot_sha256"]).status_code == 409
    source_file.unlink()
    missing = ok(client.get(gate_url))
    assert "document_bytes_unavailable:" + doc in missing["current"]["blockers"]
    source_file.write_bytes(original)
    assert ok(client.get(gate_url))["history"][0]["is_current"]

    # A conflicting value must invalidate both snapshots, including history
    # currentness, while preserving the historical stored field values.
    add("identity.given_name", "Changed fictional name")
    assert not ok(client.get(prep + "/preview"))["verified_subset_complete"]
    assert not ok(client.get(rep_root + "/preparation"))["internal_data_bridge_ready"]
    old_study = ok(client.get(prep + "/packets"))[0]
    old_rep = ok(client.get(rep_root + "/packets"))[0]
    assert not old_study["matches_current_snapshot"]
    assert not old_rep["is_current"]
    assert old_study["fields"] == study_packet["fields"]
    assert old_rep["fields"] == rep_packet["fields"]
    after = ok(client.get(gate_url))
    assert not after["current"]["internal_checkpoint_ready"]
    assert not after["history"][0]["is_current"]
    assert after["history"][0]["snapshot"] == saved["snapshot"]
    assert checkpoint(gate["snapshot_sha256"]).status_code == 409
    who.update(sub="unassigned-outsider", email="outsider@example.test")
    assert client.get(prep + "/packets").status_code == 404
    assert client.get(rep_root + "/packets").status_code == 404

    assert client.get(gate_url).status_code == 404
    assert checkpoint(gate["snapshot_sha256"]).status_code == 404
