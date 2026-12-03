"""Case-scoped supplemental collection and former-partner selection review.

A reviewed collection proves only consistency with its recorded sources.
It cannot determine which historic periods meet an IRCC relevance threshold.
"""
from sqlalchemy import select

from app.applicant_supplemental_history_models import ApplicantSupplementalHistory
from app.imm5476_case_preview import _field_status

SELECTION_PATH = "repeat_collection.previous_relationship_selection"
FORMER_KEYS = ("family_name", "given_name", "date_of_birth", "relationship_type",
               "start_date", "end_date")
CONTROLLERS = {"previous_relationship": "history.has_previous_relationships",
               "foreign_residence": "history.has_foreign_residences"}


def reconcile(*, case, collections, records, coverage_fields, facts, documents, scans):
    values = {f["canonical_path"]: f["value"] for f in coverage_fields
              if f["status"] == "verified_source_value" and f["condition_state"] == "active"}
    by_kind = {c["kind"]: c for c in collections}
    facts = [f for f in facts if f.org_id == case.org_id and f.case_id == case.id
             and f.review_status != "rejected"]
    records = [r for r in records if r.org_id == case.org_id and r.client_id == case.client_id
               and r.kind in CONTROLLERS]
    docs = {d.id:d for d in documents if d.org_id == case.org_id and d.case_id == case.id}
    proof_facts = [f for f in facts if f.field_path == SELECTION_PATH]
    proof = _field_status(SELECTION_PATH, proof_facts, docs, scans)
    blockers = []
    rows = []
    choices = []
    selected = None
    mismatches = []
    selection_required = False
    for kind, controller in CONTROLLERS.items():
        category = sorted((r for r in records if r.kind == kind), key=lambda r:str(r.id))
        collection = by_kind.get(kind, {})
        flag = values.get(controller)
        local = []
        if flag == "yes":
            if not category:
                local.append(kind + "_records_missing")
            if not collection.get("reviewed_internal_collection"):
                local.append(kind + "_collection_unreviewed")
        elif flag == "no" and category:
            # A professional must reconcile scope or correct the recorded
            # declaration. Never automatically classify the dates as irrelevant.
            local.append(kind + "_negative_declaration_records_conflict")
        elif flag not in {"yes", "no"} and (category or collection.get("has_collection_activity")):
            local.append(kind + "_declaration_unresolved")
        if kind == "previous_relationship":
            digest = collection.get("collection_sha256")
            selection_required = flag == "yes" or bool(proof_facts)
            if flag == "yes" and digest:
                choices = [{"record_id":str(r.id), "record_version":r.version,
                            "label":"Record " + str(r.id)[:8] + " · " + r.details.get("end_date",""),
                            "value":str(r.id) + ":" + digest} for r in category]
            if selection_required:
                if proof["status"] != "verified_source_value":
                    local.append("previous_relationship_selection_unverified")
                else:
                    choice = next((x for x in choices if x["value"] == proof["value"]), None)
                    if choice is None:
                        local.append("previous_relationship_selection_stale_or_invalid")
                    else:
                        selected = choice["record_id"]
                        record = next(r for r in category if str(r.id) == selected)
                        for key in FORMER_KEYS:
                            path = "history.previous_partner." + key
                            actual = record.details.get(key)
                            if not isinstance(actual,str) or not actual.strip() or values.get(path) != actual.strip():
                                mismatches.append(path)
                        if mismatches:
                            local.append("previous_relationship_selection_value_mismatch")
        blockers.extend(local)
        rows.append({"kind":kind,"declaration_state":flag,
                     "record_count":len(category),
                     "collection_sha256":collection.get("collection_sha256"),
                     "reviewed_internal_collection":bool(collection.get("reviewed_internal_collection")),
                     "blockers":sorted(set(local))})
    return {"collections":rows,"blockers":sorted(set(blockers)),
            "selection_required":selection_required,"selection_fact_path":SELECTION_PATH,
            "selection_status":proof["status"],"selected_record_id":selected,
            "selection_evidence_ids":proof["evidence_ids"],"selection_document_ids":proof["document_ids"],
            "selection_source_hashes":proof["source_hashes"],"choices":choices,
            "mismatched_field_paths":sorted(mismatches),
            "collection_sha256":by_kind.get("previous_relationship",{}).get("collection_sha256"),
            "reviewed_internal_selection":selection_required and not any(
                b.startswith("previous_relationship") for b in blockers),
            "all_official_history_fields_mapped":False,"official_form_supported":False}


def case_supplemental_reconciliation(db, case, collections, coverage_fields, facts, documents, scans):
    records = db.scalars(select(ApplicantSupplementalHistory).where(
        ApplicantSupplementalHistory.org_id == case.org_id,
        ApplicantSupplementalHistory.client_id == case.client_id)).all()
    return reconcile(case=case, collections=collections, records=records,
                     coverage_fields=coverage_fields, facts=facts, documents=documents, scans=scans)
