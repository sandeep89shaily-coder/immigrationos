"""Recorded internal package gate; no legal, eligibility or filing approval.

Bind the existing independently reviewed preparation packets, form copies,
worklist decisions and source hashes into a metadata-only checkpoint.
"""
import json
from hashlib import sha256
from uuid import UUID

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access import OrgAccess, allow, get_org_access
from app.application_package import router, MANAGERS, _case, _package, _summary
from app.db import get_db
from app.document_requirements import _read
from app.evidence_matrix import TEMPLATE_VERSION
from app.form_preparation import _render_snapshot
from app.form_preparation_models import FormPreparationPacket
from app.imm5476_packets import current_snapshot as representative_snapshot
from app.imm5476_packet_models import IMM5476ReviewPacket
from app.main import record_event
from app.models import CaseDocument
from app.package_checkpoint_models import PackageReviewCheckpoint
from app.portal_models import PortalSubmission
from app.requirement_models import RequirementDecision, RequirementDocumentReview
from app.review_snapshots import case_fingerprint
from app.storage import MAX_BYTES, load_blob

VERSION = "internal-package-checkpoint-v1"


class CaptureCheckpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    acknowledge_review_only: bool
    independently_reviewed_current_sources: bool


def _scoped(db, model, org_id, case_id):
    return db.scalars(select(model).where(
        model.org_id == org_id, model.case_id == case_id)).all()


def _matching_packet(db, model, pkg, digest, *, flag):
    rows = db.scalars(select(model).where(
        model.org_id == pkg.org_id, model.case_id == pkg.case_id,
        model.package_id == pkg.id, model.snapshot_sha256 == digest
    ).order_by(model.created_at.desc(), model.id.desc())).all()
    return next((p for p in rows if getattr(p, flag)), None)


def build_package_review(db, org_id, case_id, *, lock=False):
    case = _case(db, org_id, case_id, lock=lock)
    pkg = _package(db, org_id, case_id)
    if pkg is None:
        raise HTTPException(409, "Initialize the application package first")
    summary = _summary(db, pkg)
    study = _render_snapshot(db, org_id, case_id)
    requirements = _read(db, org_id, case_id)
    docs = {str(d.id): d for d in _scoped(db, CaseDocument, org_id, case_id)}
    scans = {str(s.document_id): s.scan_status for s in
             _scoped(db, PortalSubmission, org_id, case_id)}
    blockers = []
    if case.status == "closed":
        blockers.append("case_closed")
    if summary["sources_need_recheck"] or requirements["source_recheck_required"]:
        blockers.append("source_recheck_required")
    if summary["open_evidence_issue_count"]:
        blockers.append("open_evidence_issues")
    if not study["verified_subset_complete"]:
        blockers.append("study_preparation_unresolved")
    study_packet = _matching_packet(db, FormPreparationPacket, pkg,
        study["snapshot_sha256"], flag="verified_subset_complete")
    if study_packet is None:
        blockers.append("current_study_packet_missing")
    rep = None
    rep_packet = None
    if pkg.include_representative_form:
        _, rep = representative_snapshot(db, org_id, case_id)
        # An applicant's email is distinct from the correspondence destination.
        # Never copy the representative's address into the study form silently.
        correspondence = next((f["value"] for f in study.get("manifest_fields", [])
            if f["canonical_path"] == "application.correspondence_email"
            and f["status"] == "verified_source_value" and f["condition_state"] == "active"), None)
        rep_email = next((f["value"] for f in rep["fields"]
            if f["key"] == "representative_email" and f["status"] == "verified_source_value"), None)
        if not correspondence or not rep_email or correspondence != rep_email:
            blockers.append("representative_correspondence_email_unresolved")
        from app.address_evidence import representative_mailing_matches
        if not representative_mailing_matches(study.get("manifest_fields", []), rep["fields"]):
            blockers.append("representative_mailing_address_unresolved")
        if not rep["internal_data_bridge_ready"]:
            blockers.append("representative_preparation_unresolved")
        rep_packet = _matching_packet(db, IMM5476ReviewPacket, pkg,
            rep["snapshot_sha256"], flag="verified_observed_subset")
        if rep_packet is None or not rep_packet.field_snapshot.get("internal_data_bridge_ready"):
            blockers.append("current_representative_packet_missing")
    forms = []
    for form in summary["forms"]:
        copy = form["latest_copy"]
        if (copy is None or form["status"] != "staff_reviewed_copy"
                or not copy["reviewed_by_sub"]
                or copy["source_revision"] != form["source_revision"]):
            blockers.append("form_copy_review_required:" + form["code"])
        if copy:
            doc = docs.get(copy["document_id"])
            if (doc is None or doc.sha256 != copy["document_sha256"]
                    or scans.get(copy["document_id"], "cleared") != "cleared"):
                blockers.append("form_copy_identity_changed:" + form["code"])
        forms.append({"form_code": form["code"], "source_revision": form["source_revision"],
                      "source_observed_on": form["source_observed_on"],
                      "copy_id": copy["id"] if copy else None,
                      "document_id": copy["document_id"] if copy else None,
                      "document_sha256": copy["document_sha256"] if copy else None,
                      "reviewed_by_sub": copy["reviewed_by_sub"] if copy else None,
                      "status": form["status"]})
    decision_rows = _scoped(db, RequirementDecision, org_id, case_id)
    latest = {}
    for row in sorted(decision_rows, key=lambda r: r.revision):
        latest[row.requirement_key] = row
    doc_reviews = _scoped(db, RequirementDocumentReview, org_id, case_id)
    reviewed = []
    for req in requirements["requirements"]:
        key = req["key"]
        decision = latest.get(key)
        if req["kind"] == "conditional_document" and (
                decision is None or decision.source_template_version != TEMPLATE_VERSION
                or not decision.reviewed_by_sub):
            blockers.append("requirement_applicability_review_required:" + key)
        valid_docs = []
        for row in doc_reviews:
            if row.requirement_key != key or row.decision != "accepted":
                continue
            doc = docs.get(str(row.document_id))
            if (doc is not None and doc.sha256 == row.document_sha256
                    and str(doc.id) in req["document_ids"]
                    and scans.get(str(doc.id)) == "cleared"
                    and row.source_template_version == TEMPLATE_VERSION
                    and row.reviewed_by_sub):
                valid_docs.append({"review_id": str(row.id), "document_id": str(doc.id),
                                   "sha256": doc.sha256, "reviewed_by_sub": row.reviewed_by_sub})
        if req["status"] not in ("professionally_marked_not_applicable",
                                "staff_reviewed_document", "facts_verified"):
            blockers.append("requirement_review_required:" + key)
        if req["kind"] != "verified_facts" and req["applicability"] == "required" and not valid_docs:
            blockers.append("cleared_reviewed_document_required:" + key)
        reviewed.append({"key": key, "status": req["status"],
                         "applicability": req["applicability"],
                         "decision_id": str(decision.id) if decision else None,
                         "decision_revision": decision.revision if decision else None,
                         "documents": sorted(valid_docs, key=lambda d: d["review_id"])})
    if any(s != "cleared" for s in scans.values()):
        blockers.append("unresolved_portal_scan")
    # Do not turn a metadata-only receipt into an integrity assertion. Once
    # the recorded evidence gate is clear, re-read the bounded encrypted
    # case files; missing, altered, oversized or unavailable bytes fail closed.
    # This is a synchronous dev-only limit, not an enterprise storage audit.
    blob_integrity_checked = False
    if not blockers:
        if (len(docs) > 100 or sum(d.size_bytes for d in docs.values()) > 64 * 1024 * 1024
                or any(not 0 < d.size_bytes <= MAX_BYTES for d in docs.values())):
            blockers.append("document_integrity_check_limit")
        else:
            for doc_id, doc in sorted(docs.items()):
                try:
                    raw = load_blob(doc.storage_key)
                except (HTTPException, OSError):
                    blockers.append("document_bytes_unavailable:" + doc_id)
                    continue
                if len(raw) != doc.size_bytes or sha256(raw).hexdigest() != doc.sha256:
                    blockers.append("document_bytes_changed:" + doc_id)
            blob_integrity_checked = not blockers
    snapshot = {
        "version": VERSION, "org_id": str(org_id), "case_id": str(case_id),
        "package_id": str(pkg.id), "filing_context": pkg.filing_context,
        "profile_version": pkg.profile_version, "case_status": case.status,
        "blob_integrity_checked": blob_integrity_checked,
        "case_evidence_sha256": case_fingerprint(db, org_id, case_id, pkg.filing_context),
        "study_preparation_sha256": study["snapshot_sha256"],
        "study_packet_id": str(study_packet.id) if study_packet else None,
        "representative_preparation_sha256": rep["snapshot_sha256"] if rep else None,
        "representative_packet_id": str(rep_packet.id) if rep_packet else None,
        "forms": forms, "requirements": reviewed,
        "blockers": sorted(set(blockers)),
    }
    digest = sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=False).encode()).hexdigest()
    return {**snapshot, "snapshot_sha256": digest, "internal_checkpoint_ready": not blockers,
            "official_application_ready": False, "official_validation_verified": False,
            "submission_supported": False,
            "warning": "Recorded internal subset only. Not full case completeness, legal approval, "
                       "production storage certification, IRCC validation or filing authorization."}


def _view(row, current):
    return {"id": str(row.id), "created_at": row.created_at.isoformat(),
            "created_by_sub": row.created_by_sub, "snapshot_sha256": row.snapshot_sha256,
            "snapshot": row.snapshot, "is_current": (
                current["internal_checkpoint_ready"] and
                current["snapshot_sha256"] == row.snapshot_sha256),
            "official_application_ready": False, "submission_supported": False}


@router.get("/internal-review")
def preview_review(org_id: UUID, case_id: UUID, response: Response,
                   db: Session = Depends(get_db), access: OrgAccess = Depends(get_org_access)):
    allow(access, MANAGERS)
    response.headers["Cache-Control"] = "no-store"
    current = build_package_review(db, org_id, case_id)
    rows = db.scalars(select(PackageReviewCheckpoint).where(
        PackageReviewCheckpoint.org_id == org_id, PackageReviewCheckpoint.case_id == case_id
    ).order_by(PackageReviewCheckpoint.created_at.desc(),
               PackageReviewCheckpoint.id.desc()).limit(25)).all()
    return {"current": current, "history": [_view(r, current) for r in rows]}


@router.post("/internal-review", status_code=201)
def capture_review(org_id: UUID, case_id: UUID, payload: CaptureCheckpoint, response: Response,
                   db: Session = Depends(get_db), access: OrgAccess = Depends(get_org_access)):
    allow(access, MANAGERS)
    if not payload.acknowledge_review_only or not payload.independently_reviewed_current_sources:
        raise HTTPException(422, "Confirm independent source review and internal-only checkpoint")
    current = build_package_review(db, org_id, case_id, lock=True)
    if current["snapshot_sha256"] != payload.expected_sha256:
        raise HTTPException(409, "Package evidence changed; refresh the review")
    if not current["internal_checkpoint_ready"]:
        raise HTTPException(409, "Resolve all recorded internal checkpoint blockers")
    row = PackageReviewCheckpoint(org_id=org_id, case_id=case_id,
        package_id=UUID(current["package_id"]), snapshot_sha256=current["snapshot_sha256"],
        snapshot=current, created_by_sub=access.principal.sub)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This internal checkpoint already exists") from None
    record_event(db, access, "package.internal_checkpoint_recorded", "case", case_id,
                 {"checkpoint_id": str(row.id), "snapshot_sha256": row.snapshot_sha256})
    result = _view(row, current)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result
