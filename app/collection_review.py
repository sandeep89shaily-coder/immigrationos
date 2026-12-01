"""Internal collection completeness review; no official form or eligibility claim."""
from hashlib import sha256
import json

from sqlalchemy import select

from app.applicant_history_models import ApplicantHistory
from app.applicant_supplemental_history_models import ApplicantSupplementalHistory
from app.applicant_models import FamilyMember
from app.form_mapping import FormMappingBlocked, resolve_verified_form_fields
from app.models import CaseDocument, CaseFact
from app.repeatable_intake_models import ClientRepeatableDecision, ClientRepeatableProposal

KINDS = ("family", "employment", "education", "previous_relationship", "foreign_residence")
SUPPLEMENTAL_KINDS = ("previous_relationship", "foreign_residence")
HISTORY_REQUIRED = {
    "employment": ("start_date", "employer", "position", "country", "employment_status"),
    "education": ("start_date", "institution", "program", "country"),
    "previous_relationship": ("relationship_type", "family_name", "given_name", "start_date", "end_date"),
    "foreign_residence": ("country", "status", "start_date", "end_date"),
}
FAMILY_FIELDS = ("relationship", "given_name", "family_name", "date_of_birth", "citizenship")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def collection_prefix(kind):
    if kind == "family":
        return "family.r_"
    return f"{'supplemental' if kind in SUPPLEMENTAL_KINDS else 'history'}.{kind}.r_"


def collection_review(*, case, kind, records, facts, documents, scans,
                      pending_proposals=0):
    """Bind an explicit reviewed completeness declaration to exact record IDs,
    versions and contents; independently verify every populated record field.
    An empty collection is not verified without its own reviewed declaration.
    """
    if kind not in KINDS:
        raise ValueError("Unsupported collection")
    records = list(records)
    facts = [f for f in facts if f.review_status != "rejected"]
    documents = list(documents)
    ids = set()
    rows = []
    expected = {}
    for row in records:
        if (row.org_id != case.org_id or row.client_id != case.client_id
                or row.id in ids or type(row.version) is not int or row.version < 1):
            raise FormMappingBlocked("Invalid collection record scope or identity")
        ids.add(row.id)
        if kind == "family":
            fields = {k: getattr(row, k) for k in FAMILY_FIELDS}
            if not all(isinstance(fields[k], str) and fields[k].strip()
                       for k in FAMILY_FIELDS[:3]):
                raise FormMappingBlocked("Required family fields missing")
        else:
            if row.kind != kind:
                raise FormMappingBlocked("Invalid history record category")
            fields = dict(row.details)
            if not all(isinstance(fields.get(k), str) and fields[k].strip()
                       for k in HISTORY_REQUIRED[kind]):
                raise FormMappingBlocked("Required history fields missing")
        prefix = collection_prefix(kind) + row.id.hex
        for k, value in fields.items():
            if value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise FormMappingBlocked("Invalid collection field")
            expected[f"{prefix}.{k}"] = value.strip()
        rows.append({"id": str(row.id), "version": row.version, "fields": fields})
    rows.sort(key=lambda r: r["id"])
    digest = _digest({"schema": "collection-review-v1", "org": str(case.org_id),
                      "case": str(case.id), "client": str(case.client_id),
                      "kind": kind, "records": rows})
    proof_path = f"repeat_collection.{kind}"
    present = bool(records or pending_proposals or
                   any(f.field_path == proof_path for f in facts))
    blockers = []
    if pending_proposals:
        blockers.append("unreviewed_client_proposals")
    if case.status == "closed":
        blockers.append("case_closed")
    # A live source for an absent row/field cannot be silently ignored.
    prefix = collection_prefix(kind)
    if any(f.field_path.startswith(prefix) and f.field_path not in expected for f in facts):
        blockers.append("unmatched_collection_evidence")
        present = True
    mapping = {p: p for p in (*expected, proof_path)}
    source_digest = None
    try:
        packet = resolve_verified_form_fields(
            org_id=case.org_id, case_id=case.id, field_to_canonical=mapping,
            facts=facts, documents=documents, scan_status_by_document=scans)
    except FormMappingBlocked:
        blockers.append("reviewed_cleared_collection_evidence_missing_or_conflicting")
    else:
        if packet.values[proof_path] != digest:
            blockers.append("collection_declaration_stale")
        if any(packet.values[path] != value for path, value in expected.items()):
            blockers.append("record_value_disagrees_with_evidence")
        source_digest = packet.source_sha256
    return {"kind": kind, "record_count": len(rows), "record_versions": [
                {"id": r["id"], "version": r["version"]} for r in rows],
            "collection_sha256": digest, "review_fact_path": proof_path,
            "reviewed_evidence_sha256": source_digest,
            "pending_proposal_count": pending_proposals,
            "has_collection_activity": present,
            "blockers": sorted(set(blockers)),
            "reviewed_internal_collection": not blockers,
            "official_form_supported": False}


def case_collection_reviews(db, case, scans, *, facts=None, documents=None):
    """Load only the current case's facts and the associated client's records."""
    org, cid, client = case.org_id, case.id, case.client_id
    if facts is None:
        facts = db.scalars(select(CaseFact).where(
            CaseFact.org_id == org, CaseFact.case_id == cid)).all()
    if documents is None:
        documents = db.scalars(select(CaseDocument).where(
            CaseDocument.org_id == org, CaseDocument.case_id == cid)).all()
    family = db.scalars(select(FamilyMember).where(
        FamilyMember.org_id == org, FamilyMember.client_id == client)).all()
    employment = db.scalars(select(ApplicantHistory).where(
        ApplicantHistory.org_id == org, ApplicantHistory.client_id == client,
        ApplicantHistory.kind == "employment")).all()
    education = db.scalars(select(ApplicantHistory).where(
        ApplicantHistory.org_id == org, ApplicantHistory.client_id == client,
        ApplicantHistory.kind == "education")).all()
    supplemental = db.scalars(select(ApplicantSupplementalHistory).where(
        ApplicantSupplementalHistory.org_id == org,
        ApplicantSupplementalHistory.client_id == client,
        ApplicantSupplementalHistory.kind.in_(SUPPLEMENTAL_KINDS))).all()
    proposals = db.scalars(select(ClientRepeatableProposal).where(
        ClientRepeatableProposal.org_id == org, ClientRepeatableProposal.case_id == cid,
        ClientRepeatableProposal.kind.in_(KINDS))).all()
    decisions = db.scalars(select(ClientRepeatableDecision).where(
        ClientRepeatableDecision.org_id == org, ClientRepeatableDecision.case_id == cid)).all()
    decided = {d.proposal_id for d in decisions}
    results = []
    for kind, records in (("family", family), ("employment", employment), ("education", education),
                          *((k, [r for r in supplemental if r.kind == k]) for k in SUPPLEMENTAL_KINDS)):
        try:
            result = collection_review(
                case=case, kind=kind, records=records, facts=facts,
                documents=documents, scans=scans,
                pending_proposals=sum(p.kind == kind and p.id not in decided for p in proposals))
        except FormMappingBlocked:
            result = {"kind": kind, "has_collection_activity": True,
                      "reviewed_internal_collection": False,
                      "blockers": ["invalid_collection_record"], "official_form_supported": False}
        results.append(result)
    return results
