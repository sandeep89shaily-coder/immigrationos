"""Synthetic highest education selection tests; no inference of eligibility."""
from types import SimpleNamespace as NS
from uuid import uuid4

from app.education_reconciliation import reconcile, selection_value, SELECTION_PATH, FIELD_LINKS
from app.collection_review import collection_review


def fixture():
    org, case_id, client_id, doc_id = (uuid4() for _ in range(4))
    case = NS(org_id=org, id=case_id, client_id=client_id, status="open")
    doc = NS(org_id=org, case_id=case_id, id=doc_id, sha256="a"*64)
    row = NS(org_id=org, client_id=client_id, id=uuid4(), version=1,
             kind="education", details={"start_date":"2019-09-01", "end_date":"2023-06-30",
                "institution":"Fictional university", "country":"Fictionland",
                "program":"Synthetic degree", "field_of_study":"Engineering",
                "city":"Example city", "region":"Example region"})
    facts = []
    scans = {doc_id:"cleared"}
    def add(path, value):
        facts.append(NS(org_id=org, case_id=case_id, id=uuid4(), field_path=path,
                        value=value, document_id=doc_id, review_status="verified",
                        reviewed_by_sub="fixture-reviewer"))
    def collection(records):
        return collection_review(case=case, kind="education", records=records,
                                 facts=facts, documents=[doc], scans=scans)
    for key, value in row.details.items():
        add(f"history.education.r_{row.id.hex}.{key}", value)
    add("repeat_collection.education", collection([row])["collection_sha256"])
    fields = [{"canonical_path":"education.has_postsecondary", "value":"yes",
               "condition_state":"active", "status":"verified_source_value"}]
    for path,key in FIELD_LINKS.items():
        value = row.details[key]
        if key.endswith("_date"):
            value = value[:7]
        fields.append({"canonical_path":path,"value":value,"condition_state":"active",
                       "status":"verified_source_value"})
    def report(records=None):
        records = [row] if records is None else records
        return reconcile(case=case, records=records, collection=collection(records),
                         coverage_fields=fields, facts=facts, documents=[doc], scans=scans)
    return case, row, facts, scans, fields, add, report


def test_highest_selection_is_explicit_and_bound_to_collection_version():
    case, row, facts, scans, fields, add, report = fixture()
    initial = report()
    assert not initial["reviewed_internal_selection"]
    assert "highest_prior_education_selection_unverified" in initial["blockers"]
    add(SELECTION_PATH, initial["choices"][0]["value"])
    assert report()["reviewed_internal_selection"]
    assert report()["selected_record_id"] == str(row.id)
    assert not report()["highest_qualification_independently_established"]
    fields[1]["value"] = "2018-09"
    assert "highest_prior_education_record_mismatch" in report()["blockers"]
    fields[1]["value"] = "2019-09"
    row.version += 1
    assert "highest_prior_education_selection_stale_or_invalid" in report()["blockers"]
    assert "education_collection_unreviewed" in report()["blockers"]
    assert not report()["reviewed_internal_selection"]


def test_negative_with_existing_records_requires_explicit_review_and_scan():
    case, row, facts, scans, fields, add, report = fixture()
    fields[0]["value"] = "no"
    initial = report()
    assert initial["choices"][0]["record_id"] is None
    assert not initial["reviewed_internal_selection"]
    add(SELECTION_PATH, initial["choices"][0]["value"])
    assert report()["reviewed_internal_selection"]
    scans[next(iter(scans))] = "quarantined"
    assert not report()["reviewed_internal_selection"]


def test_affirmative_with_no_record_is_blocked():
    case, row, facts, scans, fields, add, report = fixture()
    data = report([])
    assert "highest_prior_education_record_missing" in data["blockers"]
    assert not data["reviewed_internal_selection"]
    assert data["choices"] == []


def test_foreign_record_selection_cannot_substitute_for_current_case_record():
    case, row, facts, scans, fields, add, report = fixture()
    initial = report()
    add(SELECTION_PATH, selection_value(str(uuid4()), initial["collection_sha256"]))
    assert "highest_prior_education_selection_stale_or_invalid" in report()["blockers"]
    assert report()["selected_record_id"] is None
    assert not report()["reviewed_internal_selection"]


def test_selection_proof_is_not_reused_after_source_disposition_changes():
    case, row, facts, scans, fields, add, report = fixture()
    initial = report()
    add(SELECTION_PATH, initial["choices"][0]["value"])
    assert report()["reviewed_internal_selection"]
    facts[-1].review_status = "pending"
    assert "highest_prior_education_selection_unverified" in report()["blockers"]
    facts[-1].review_status = "verified"
    facts[-1].reviewed_by_sub = None
    assert not report()["reviewed_internal_selection"]
