"""Fictional collection evidence and case scope regressions."""
from types import SimpleNamespace as NS
from uuid import UUID, uuid4

from app.collection_review import collection_review
from tests.test_applicant_histories import context
from tests.test_application_package import add_pdf


def test_collection_proof_is_version_and_document_bound():
    org, cid, client, rid, did = (uuid4() for _ in range(5))
    case = NS(org_id=org, id=cid, client_id=client, status="open")
    row = NS(org_id=org, client_id=client, id=rid, version=1,
             relationship="child", given_name="Fiction", family_name="Example",
             date_of_birth=None, citizenship=None)
    doc = NS(org_id=org, case_id=cid, id=did, sha256="a"*64)
    facts = []
    scans = {did: "cleared"}
    def report(records=(row,), pending=0):
        return collection_review(case=case, kind="family", records=records,
                                 facts=facts, documents=[doc], scans=scans,
                                 pending_proposals=pending)
    def fact(path, value):
        facts.append(NS(org_id=org, case_id=cid, id=uuid4(), field_path=path,
                        value=value, document_id=did, review_status="verified",
                        reviewed_by_sub="fictional-reviewer"))
    initial = report()
    assert not initial["reviewed_internal_collection"]
    assert not report(())["reviewed_internal_collection"]
    for key in ("relationship", "given_name", "family_name"):
        fact(f"family.r_{rid.hex}.{key}", getattr(row, key))
    fact(initial["review_fact_path"], initial["collection_sha256"])
    reviewed = report()
    assert reviewed["reviewed_internal_collection"]
    assert reviewed["official_form_supported"] is False
    assert not report(pending=1)["reviewed_internal_collection"]
    assert not report(())["reviewed_internal_collection"]
    scans[did] = "quarantined"
    assert not report()["reviewed_internal_collection"]
    scans[did] = "cleared"
    doc.sha256 = "b"*64
    assert report()["reviewed_evidence_sha256"] != reviewed["reviewed_evidence_sha256"]
    row.version += 1
    assert "collection_declaration_stale" in report()["blockers"]
    row.given_name = "Changed"
    assert "record_value_disagrees_with_evidence" in report()["blockers"]


def test_family_link_is_pending_and_collection_review_blocks_packet(api):
    client, who, _ = api
    org, case, cid, _ = context(api, "collection-family-review")
    root = f"/api/v1/orgs/{org}/cases/{case}"
    relative = client.post(f"/api/v1/orgs/{org}/clients/{cid}/family", json={
        "relationship":"child", "given_name":"Fiction", "family_name":"Example"})
    assert relative.status_code == 201, relative.text
    rid = relative.json()["id"]
    doc = add_pdf(api, org, case)
    linked = client.post(root + f"/family/{rid}/fields/given_name/evidence",
                         json={"document_id":doc})
    assert linked.status_code == 201, linked.text
    assert linked.json()["review_status"] == "pending"
    report = client.get(root + "/repeat-collection-review")
    assert report.status_code == 200, report.text
    family = report.json()["collections"][0]
    assert family["record_count"] == 1
    assert not family["reviewed_internal_collection"]
    packet = client.get(root + "/form-preparation/preview")
    assert packet.status_code == 200, packet.text
    assert "repeat_collection_review_unresolved" in packet.json()["blockers"]
    who["sub"] = "unassigned-outsider"
    assert client.get(root + "/repeat-collection-review").status_code == 404


def test_employment_review_order_independent_and_stale_proofs_fail_closed():
    org, cid, client, did = (uuid4() for _ in range(4))
    case = NS(org_id=org, id=cid, client_id=client, status="open")
    doc = NS(org_id=org, case_id=cid, id=did, sha256="a"*64)
    rows = [NS(org_id=org, client_id=client, id=uuid4(), version=1,
               kind="employment", details={
                   "start_date": start, "employer": employer,
                   "position": "Synthetic tester", "country": "Fictionland",
                   "employment_status": "employed", "end_date": None})
            for start, employer in (("2020-01-01", "Fiction A"),
                                    ("2023-01-01", "Fiction B"))]
    facts = []
    def report(records=None, pending=0):
        return collection_review(case=case, kind="employment",
                                 records=rows if records is None else records,
                                 facts=facts, documents=[doc], scans={did: "cleared"},
                                 pending_proposals=pending)
    def add(path, value, status="verified"):
        facts.append(NS(org_id=org, case_id=cid, id=uuid4(), field_path=path,
                        value=value, document_id=did, review_status=status,
                        reviewed_by_sub="fictional-reviewer" if status == "verified" else None))
    initial = report()
    for row in rows:
        for key, value in row.details.items():
            if value is not None:
                add(f"history.employment.r_{row.id.hex}.{key}", value)
    add(initial["review_fact_path"], initial["collection_sha256"])
    reviewed = report()
    assert reviewed["reviewed_internal_collection"]
    assert reviewed["record_count"] == 2
    assert report(list(reversed(rows))) == reviewed
    assert not report(pending=1)["reviewed_internal_collection"]
    assert "unmatched_collection_evidence" in report(rows[:1])["blockers"]
    rows[0].version += 1
    fresh = report()
    assert "collection_declaration_stale" in fresh["blockers"]
    # A fresh declaration must not silently override an older reviewed one.
    # A separate audited supersession workflow is still required.
    add(fresh["review_fact_path"], fresh["collection_sha256"])
    assert not report()["reviewed_internal_collection"]


def test_empty_collection_needs_explicit_reviewed_declaration():
    org, cid, client, did = (uuid4() for _ in range(4))
    case = NS(org_id=org, id=cid, client_id=client, status="open")
    doc = NS(org_id=org, case_id=cid, id=did, sha256="a"*64)
    facts = []
    def report():
        return collection_review(case=case, kind="employment", records=[],
                                 facts=facts, documents=[doc], scans={did: "cleared"})
    initial = report()
    assert initial["record_count"] == 0
    assert not initial["reviewed_internal_collection"]
    proof = NS(org_id=org, case_id=cid, id=uuid4(),
               field_path=initial["review_fact_path"],
               value=initial["collection_sha256"], document_id=did,
               review_status="pending", reviewed_by_sub=None)
    facts.append(proof)
    assert not report()["reviewed_internal_collection"]
    proof.review_status = "verified"
    proof.reviewed_by_sub = "fictional-reviewer"
    assert report()["reviewed_internal_collection"]
    proof.case_id = uuid4()
    assert not report()["reviewed_internal_collection"]
    assert report()["official_form_supported"] is False


def test_collection_supersession_requires_review_scope_scan_and_keeps_audit(api):
    from app.models import AuditEvent, CaseFact, CaseIssue
    from app.portal_models import DocumentRequest, PortalSubmission
    from sqlalchemy import select
    client, who, factory = api
    org, case, _, _ = context(api, "collection-supersession")
    root = f"/api/v1/orgs/{org}/cases/{case}"
    doc = add_pdf(api, org, case)
    path = "repeat_collection.family"
    def add(value, field=path):
        response = client.post(root + "/facts", json={
            "field_path": field, "value": value, "document_id": doc})
        assert response.status_code == 201, response.text
        return response.json()["id"]
    def verify(fid):
        response = client.post(root + f"/facts/{fid}/review",
                               json={"status": "verified"})
        assert response.status_code == 200, response.text
    old, replacement = add("a"*64), add("b"*64)
    verify(old)
    route = root + f"/facts/{old}/supersede-collection"
    payload = {"replacement_fact_id": replacement,
               "expected_live_fact_ids": [old, replacement],
               "reason_code": "updated_collection"}
    assert client.post(route, json=payload).status_code == 409
    verify(replacement)
    assert client.post(route, json=payload).status_code == 409
    with factory() as db:
        request = DocumentRequest(id=uuid4(), org_id=UUID(org), case_id=UUID(case),
                                  title="Fictional source", document_type="ircc_form",
                                  status="received", created_by_sub="test-user-a")
        db.add(request)
        db.flush()
        db.add(PortalSubmission(org_id=UUID(org), case_id=UUID(case),
                                request_id=request.id, document_id=UUID(doc),
                                uploaded_by_sub="test-user-a", scan_status="cleared"))
        db.commit()
    other = add("c"*64, "repeat_collection.employment")
    verify(other)
    assert client.post(route, json={**payload,
                       "replacement_fact_id": other}).status_code == 409
    assert client.post(route, json={**payload,
                       "expected_live_fact_ids": [old, other]}).status_code == 409
    with factory() as db:
        before = db.get(CaseFact, UUID(old))
        original_review = (before.reviewed_by_sub, before.reviewed_at,
                           before.value, before.document_id)
    response = client.post(route, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["official_form_generation_allowed"] is False
    assert client.post(route, json=payload).status_code == 409
    with factory() as db:
        retired = db.get(CaseFact, UUID(old))
        assert retired.review_status == "rejected"
        assert (retired.reviewed_by_sub, retired.reviewed_at,
                retired.value, retired.document_id) == original_review
        assert db.get(CaseFact, UUID(replacement)).review_status == "verified"
        event = db.scalar(select(AuditEvent).where(
            AuditEvent.resource_id == UUID(old),
            AuditEvent.action == "fact.collection_superseded"))
        assert event.details["replacement_fact_id"] == replacement
        assert event.details["previous_status"] == "verified"
        assert db.scalar(select(CaseIssue).where(CaseIssue.case_id == UUID(case),
                                                CaseIssue.status == "open")) is not None
    who["sub"] = "unassigned-outsider"
    assert client.post(route, json=payload).status_code == 404


def test_retire_absent_collection_field_requires_current_collection_and_keeps_audit(api):
    from app.models import AuditEvent, CaseFact
    from sqlalchemy import select
    client, who, factory = api
    org, case, cid, _ = context(api, "collection-retirement")
    root = f"/api/v1/orgs/{org}/cases/{case}"
    relative = client.post(f"/api/v1/orgs/{org}/clients/{cid}/family", json={
        "relationship": "child", "given_name": "Fiction", "family_name": "Example"})
    assert relative.status_code == 201, relative.text
    rid = UUID(relative.json()["id"])
    doc = add_pdf(api, org, case)
    def reviewed_fact(path):
        added = client.post(root + "/facts", json={
            "field_path": path, "value": "Fictional", "document_id": doc})
        assert added.status_code == 201, added.text
        fid = added.json()["id"]
        verified = client.post(root + f"/facts/{fid}/review", json={"status": "verified"})
        assert verified.status_code == 200, verified.text
        return fid
    present = reviewed_fact(f"family.r_{rid.hex}.given_name")
    absent = reviewed_fact(f"family.r_{rid.hex}.citizenship")
    report = client.get(root + "/repeat-collection-review").json()["collections"][0]
    digest = report["collection_sha256"]
    def retire(fid, expected, ids):
        return client.post(root + f"/facts/{fid}/retire-absent-collection-field",
            json={"expected_collection_sha256": expected, "expected_live_fact_ids": ids})
    assert retire(present, digest, [present]).status_code == 409
    assert retire(absent, "0"*64, [absent]).status_code == 409
    assert retire(absent, digest, [absent, absent]).status_code == 409
    result = retire(absent, digest, [absent])
    assert result.status_code == 200, result.text
    assert result.json()["official_form_generation_allowed"] is False
    assert retire(absent, digest, [absent]).status_code == 409
    with factory() as db:
        retired = db.get(CaseFact, UUID(absent))
        assert retired.review_status == "rejected"
        assert retired.value == "Fictional"
        assert retired.reviewed_by_sub
        audit = db.scalar(select(AuditEvent).where(
            AuditEvent.resource_id == UUID(absent),
            AuditEvent.action == "fact.absent_collection_field_retired"))
        assert audit.details["collection_sha256"] == digest
    after = client.get(root + "/repeat-collection-review").json()["collections"][0]
    assert not after["reviewed_internal_collection"]
    assert "unmatched_collection_evidence" not in after["blockers"]
    who["sub"] = "unassigned-outsider"
    assert retire(absent, digest, [absent]).status_code == 404
