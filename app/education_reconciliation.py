"""Explicit highest-prior-education selection bound to the reviewed collection.

Never infers qualification level or highest credential from dates or labels.
A professional chooses a record or attests that recorded periods are not
post-secondary; the source must independently be reviewed and scan-cleared.
"""
from sqlalchemy import select

from app.applicant_history_models import ApplicantHistory
from app.imm5476_case_preview import _field_status

SELECTION_PATH = "repeat_collection.education_selection"
FIELD_LINKS = {
    "education.highest_prior_start_month": "start_date",
    "education.highest_prior_end_month": "end_date",
    "education.highest_prior_field": "field_of_study",
    "education.highest_prior_institution": "institution",
    "education.highest_prior_city": "city",
    "education.highest_prior_country": "country",
    "education.highest_prior_province": "region",
}


def selection_value(record_id, collection_sha256):
    return f"{record_id}:{collection_sha256}"


def reconcile(*, case, records, collection, coverage_fields, facts, documents, scans):
    values = {f["canonical_path"]: f["value"] for f in coverage_fields
              if f["status"] == "verified_source_value" and f["condition_state"] == "active"}
    flag = values.get("education.has_postsecondary")
    records = [r for r in records if r.org_id == case.org_id and r.client_id == case.client_id
               and r.kind == "education"]
    records.sort(key=lambda r: str(r.id))
    scoped_facts = [f for f in facts if f.org_id == case.org_id and f.case_id == case.id
                    and f.field_path == SELECTION_PATH and f.review_status != "rejected"]
    scoped_docs = {d.id: d for d in documents if d.org_id == case.org_id and d.case_id == case.id}
    proof = _field_status(SELECTION_PATH, scoped_facts, scoped_docs, scans)
    digest = collection.get("collection_sha256")
    required = flag == "yes" or bool(records or scoped_facts)
    blockers = []
    choices = []
    if digest and flag == "yes":
        choices = [{"record_id": str(r.id), "record_version": r.version,
                    "label": r.details.get("institution", "Education record"),
                    "value": selection_value(str(r.id), digest)} for r in records]
    elif digest and flag == "no" and required:
        choices = [{"record_id": None, "record_version": None,
                    "label": "No recorded period is post-secondary",
                    "value": selection_value("none", digest)}]
    selected = None
    mismatch = []
    if required:
        if flag not in {"yes", "no"}:
            blockers.append("education_declaration_unresolved")
        if not collection.get("reviewed_internal_collection"):
            blockers.append("education_collection_unreviewed")
        if flag == "yes" and not records:
            blockers.append("highest_prior_education_record_missing")
        if proof["status"] != "verified_source_value":
            blockers.append("highest_prior_education_selection_unverified")
        else:
            choice = next((c for c in choices if c["value"] == proof["value"]), None)
            if choice is None:
                blockers.append("highest_prior_education_selection_stale_or_invalid")
            elif flag == "yes":
                selected = choice["record_id"]
                record = next(r for r in records if str(r.id) == selected)
                for path, key in FIELD_LINKS.items():
                    value = record.details.get(key)
                    if key in {"start_date", "end_date"} and isinstance(value, str):
                        value = value[:7]
                    if not isinstance(value, str) or not value.strip() or values.get(path) != value.strip():
                        mismatch.append(path)
                if mismatch:
                    blockers.append("highest_prior_education_record_mismatch")
    return {
        "selection_required": required,
        "selection_fact_path": SELECTION_PATH,
        "collection_sha256": digest,
        "selection_status": proof["status"],
        "selected_record_id": selected,
        "selection_evidence_ids": proof["evidence_ids"],
        "selection_document_ids": proof["document_ids"],
        "selection_source_hashes": proof["source_hashes"],
        "choices": choices,
        "mismatched_field_paths": sorted(mismatch),
        "blockers": sorted(set(blockers)),
        "reviewed_internal_selection": required and not blockers,
        "highest_qualification_independently_established": False,
        "official_form_supported": False,
    }


def case_education_reconciliation(db, case, collection, coverage_fields, facts, documents, scans):
    records = db.scalars(select(ApplicantHistory).where(
        ApplicantHistory.org_id == case.org_id, ApplicantHistory.client_id == case.client_id,
        ApplicantHistory.kind == "education")).all()
    return reconcile(case=case, records=records, collection=collection,
                     coverage_fields=coverage_fields, facts=facts, documents=documents, scans=scans)
