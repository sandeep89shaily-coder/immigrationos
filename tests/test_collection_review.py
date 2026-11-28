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
