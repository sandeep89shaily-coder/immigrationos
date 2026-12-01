"""Positive path for immutable internal form packets using fictional cleared sources."""
from uuid import UUID, uuid4

from app import form_preparation as prep
from app.models import CaseDocument, CaseFact
from app.form_preparation_models import FormPreparationPacket
from app.ircc_registry import REGISTRY
from app.form_manifest import MANIFESTS
from tests.test_form_preparation import setup


def test_preparation_snapshot_captures_verified_subset_only(api, monkeypatch):
    client, who, factory = api
    org, case, root = setup(api, "form-prep-positive")
    doc_id = uuid4()
    with factory() as db:
        db.add(CaseDocument(id=doc_id, org_id=UUID(org), case_id=UUID(case),
                            filename="fictional-reviewed-source.pdf", document_type="passport",
                            mime_type="application/pdf", size_bytes=100,
                            sha256="d" * 64, storage_key=uuid4().hex,
                            uploaded_by_sub="test-user-a"))
        values = {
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
            "identity.date_of_birth": "2002-04-21",
            "identity.passport_issue_date": "2021-01-01",
            "identity.passport_expiry_date": "2031-01-01",
            "education.program_start_date": "2027-09-01",
            "education.program_end_date": "2029-06-01",
            "finance.tuition_cad": "15000.00",
            "finance.room_board_cad": "12000.00",
            "finance.other_costs_cad": "1000.00",
            "finance.expenses_paid_by": "parents",
            "education.study_level": "Bachelor's degree",
            "education.study_field": "Engineering",
            "education.school_province": "Ontario",
            "education.school_city": "Toronto",
            "education.school_address": "100 Fictional Avenue",
            "education.has_postsecondary": "no",
            "background.unauthorized_stay_study_work": "no",
            "background.refused_denied_removed": "no",
            "background.previous_canadian_application": "no",
            "background.criminal_offence": "no",
            "background.military_security_service": "no",
            "background.violent_organization_association": "no",
            "background.ill_treatment_or_desecration": "no",
            "finance.available_funds_cad": "30000.00",
            "education.dli_number": "O123456789012",
            "identity.has_other_names": "no",
            "identity.has_national_id": "no",
            "history.has_previous_relationships": "no",
            "history.has_foreign_residences": "no",
        }
        dependent = {
            "history.previous_partner.family_name",
            "history.previous_partner.given_name",
            "history.previous_partner.date_of_birth",
            "history.previous_partner.relationship_type",
            "history.previous_partner.start_date",
            "history.previous_partner.end_date",
            "identity.current_partner_start_date",
            "identity.current_partner_family_name",
            "identity.current_partner_given_name",
            "immigration.current_status_other",
            "background.tb_history_or_contact_details",
            "background.health_services_beyond_medication_details",
            "application.mailing.po_box",
            "application.residential.street_number",
            "application.residential.street_name",
            "application.residential.unit",
            "application.residential.city",
            "application.residential.country",
            "application.residential.region",
            "application.residential.postal_code",
            "identity.us_pr_card_number",
            "identity.us_pr_card_expiry_date",
            "education.highest_prior_start_month",
            "education.highest_prior_end_month",
            "education.highest_prior_field",
            "education.highest_prior_institution",
            "education.highest_prior_city",
            "education.highest_prior_country",
            "education.highest_prior_province",
            "background.unauthorized_stay_study_work_details",
            "background.refused_denied_removed_details",
            "background.previous_canadian_application_details",
            "background.criminal_offence_details",
            "background.military_security_service_details",
            "finance.expenses_payer_details",
            "identity.other_family_name", "identity.other_given_name",
            "identity.national_id_number", "identity.national_id_country",
            "identity.national_id_issue_date", "identity.national_id_expiry_date",
        }
        all_paths = {field.canonical_path
                     for section in MANIFESTS["IMM1294"].sections
                     for field in section.fields}
        assert len(all_paths) == 105
        for field_path in sorted(all_paths - dependent):
            db.add(CaseFact(org_id=UUID(org), case_id=UUID(case),
                            document_id=doc_id, field_path=field_path,
                            value=values.get(field_path, "Synthetic"),
                            review_status="verified",
                            created_by_sub="test-user-a", reviewed_by_sub="test-user-a"))
        db.commit()
    # This test explicitly injects an external scan result; production code
    # obtains status only from recorded portal submissions.
    monkeypatch.setattr(prep, "_scan_map", lambda db, org_id, case_id: {doc_id: "cleared"})
    snapshot = client.get(root + "/preview")
    assert snapshot.status_code == 200, snapshot.text
    assert snapshot.headers["Cache-Control"] == "no-store"
    data = snapshot.json()
    assert data["verified_subset_complete"] is True
    assert data["manifest_field_count"] == 105
    assert data["manifest_verified_field_count"] == 64
    assert len(data["manifest_sha256"]) == 64
    assert len(data["manifest_coverage_sha256"]) == 64
    assert len(data["manifest_evidence_sha256"]) == 64
    assert data["manifest_evidence_field_count"] == 64
    assert data["official_pdf_autofill_supported"] is False
    created = client.post(root + "/packets", json={
        "expected_sha256": data["snapshot_sha256"],
        "acknowledge_internal_subset_only": True})
    assert created.status_code == 201, created.text
    assert created.headers["Cache-Control"] == "no-store"
    assert created.json()["fields"] == data["fields"]
    assert created.json()["manifest_fields"] == data["manifest_fields"]
    assert created.json()["manifest_sha256"] == data["manifest_sha256"]
    assert created.json()["manifest_verified_field_count"] == 64
    assert created.json()["manifest_evidence_sha256"] == data["manifest_evidence_sha256"]
    assert created.json()["manifest_evidence_field_count"] == 64
    assert created.json()["submission_supported"] is False
    listed = client.get(root + "/packets").json()
    assert listed[0]["matches_current_snapshot"] is True
    assert listed[0]["current_internal_review_clear"] is True
    with factory() as db:
        expiry = db.query(CaseFact).filter(CaseFact.case_id == UUID(case),
            CaseFact.field_path == "identity.passport_expiry_date").one()
        expiry.value = "2020-01-01"
        db.commit()
    conflict = client.get(root + "/preview").json()
    assert conflict["verified_subset_complete"] is False
    assert "current_internal_manifest_unresolved" in conflict["blockers"]
    assert client.post(root + "/packets", json={
        "expected_sha256": conflict["snapshot_sha256"],
        "acknowledge_internal_subset_only": True}).status_code == 409
    with factory() as db:
        fact = db.query(CaseFact).filter(CaseFact.org_id == UUID(org),
                                       CaseFact.case_id == UUID(case)).first()
        fact.value = "Changed synthetic value"
        db.commit()
    new = client.get(root + "/preview").json()
    assert new["snapshot_sha256"] != data["snapshot_sha256"]
    assert client.post(root + "/packets", json={
        "expected_sha256": data["snapshot_sha256"],
        "acknowledge_internal_subset_only": True}).status_code == 409
    persisted = client.get(root + "/packets").json()
    assert len(persisted) == 1
    assert persisted[0]["snapshot_sha256"] == data["snapshot_sha256"]
    assert persisted[0]["matches_current_snapshot"] is False
    assert persisted[0]["current_internal_review_clear"] is False
    assert persisted[0]["verified_subset_complete"] is True
    with factory() as db:
        assert db.query(FormPreparationPacket).count() == 1


def test_legacy_six_field_packet_cannot_bypass_current_manifest_gate(api, monkeypatch):
    client, who, factory = api
    org, case, root = setup(api, "form-prep-six-only-not-enough")
    doc_id = uuid4()
    with factory() as db:
        db.add(CaseDocument(id=doc_id, org_id=UUID(org), case_id=UUID(case),
                            filename="synthetic.pdf", document_type="passport",
                            mime_type="application/pdf", size_bytes=100, sha256="e"*64,
                            storage_key=uuid4().hex, uploaded_by_sub="test-user-a"))
        for _, key in REGISTRY["IMM1294"].preview_fields:
            value = "2002-04-21" if key == "identity.date_of_birth" else "Synthetic"
            db.add(CaseFact(org_id=UUID(org), case_id=UUID(case),
                            document_id=doc_id, field_path=key,
                            value=value, review_status="verified",
                            created_by_sub="test-user-a", reviewed_by_sub="test-user-a"))
        db.commit()
    monkeypatch.setattr(prep, "_scan_map", lambda db, org_id, case_id: {doc_id:"cleared"})
    preview=client.get(root+"/preview")
    assert preview.status_code==200, preview.text
    data=preview.json()
    assert all(x["status"]=="verified_subset_field" for x in data["fields"])
    assert data["manifest_field_count"]==105
    assert data["manifest_verified_field_count"]==6
    assert "current_internal_manifest_unresolved" in data["blockers"]
    assert data["manifest_evidence_sha256"] is None
    assert data["manifest_evidence_field_count"] == 0
    assert data["verified_subset_complete"] is False
    attempt=client.post(root+"/packets",json={
        "expected_sha256":data["snapshot_sha256"],
        "acknowledge_internal_subset_only":True})
    assert attempt.status_code==409, attempt.text
    assert client.get(root+"/packets").json()==[]


def test_reviewed_coverage_cannot_bypass_manifest_evidence_resolver(api, monkeypatch):
    """If coverage and the independent resolver disagree, capture fails closed."""
    from app.form_mapping import FormMappingBlocked
    client, _, _ = api
    org, case, root = setup(api, "manifest-disagreement")
    # Synthetic coverage report for the gate disagreement; all new packet
    # captures still invoke the real evidence kernel, and may not bypass it.
    monkeypatch.setattr(prep, "reviewed_subset_report", lambda **kwargs: {
        "verified_internal_subset": True,
        "source_recheck_required": False,
        "manifest_version": MANIFESTS["IMM1294"].manifest_version,
        "manifest_sha256": MANIFESTS["IMM1294"].digest,
        "snapshot_sha256": "f" * 64,
        "internal_preview_field_count": 105,
        "verified_preview_field_count": 53,
        "fields": [],
    })
    def deny(**kwargs):
        raise FormMappingBlocked("Synthetic resolver blocked")
    monkeypatch.setattr(prep, "resolve_manifest_evidence", deny)
    snapshot = client.get(root + "/preview")
    assert snapshot.status_code == 200
    data = snapshot.json()
    assert "manifest_evidence_resolution_blocked" in data["blockers"]
    assert data["manifest_evidence_sha256"] is None
    assert data["verified_subset_complete"] is False
    assert client.post(root + "/packets", json={
        "expected_sha256": data["snapshot_sha256"],
        "acknowledge_internal_subset_only": True,
    }).status_code == 409
