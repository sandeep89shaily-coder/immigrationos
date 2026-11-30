"""Fail-closed bridge from versioned INTERNAL manifests to reviewed evidence.

This module deliberately does not map to official XFA/AcroForm identifiers,
render a PDF, decide eligibility, or authorize an IRCC submission.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Iterable, Mapping
from uuid import UUID

from app.form_manifest import FormManifest, evaluate_condition, expand_manifest
from app.form_mapping import FormMappingBlocked, ResolvedFieldPacket, resolve_verified_form_fields


@dataclass(frozen=True)
class ManifestEvidencePacket:
    manifest_sha256: str
    manifest_version: str
    form_revision: str
    filing_context: str
    field_to_canonical: dict[str, str]
    resolved: ResolvedFieldPacket
    snapshot_sha256: str
    review_only: bool = True
    official_pdf_supported: bool = False


def resolve_manifest_evidence(
    *, manifest: FormManifest, org_id: UUID, case_id: UUID,
    facts: Iterable, documents: Iterable,
    scan_status_by_document: Mapping[UUID, str],
    repeats: Mapping[str, int] | None = None,
) -> ManifestEvidencePacket:
    """Resolve applicable fields, including verified parents and repeat instances.

    Every condition parent is independently resolved through the same case-scoped,
    human-reviewed and scan-cleared evidence gate as the final mapped values.
    Unknown conditions or repeat counts block rather than silently omit fields.
    An active repeat requires a separate reviewed, scan-cleared count fact at
    repeat_cardinality.<section key>. The caller count must match that evidence.
    This is an internal review convention, not proof of real-world completeness.
    """
    facts = tuple(facts)
    # Validate scope even for historical facts. A rejected suggestion is
    # retained for audit but is not active evidence or an active repeat item.
    if any(f.org_id != org_id or f.case_id != case_id for f in facts):
        raise FormMappingBlocked("Evidence belongs to a different matter or firm")
    facts = tuple(f for f in facts if f.review_status != "rejected")
    documents = tuple(documents)
    parents: set[str] = set()
    for section in manifest.sections:
        if section.condition is not None:
            parents.add(section.condition.field_path)
        for field in section.fields:
            if field.condition is not None:
                parents.add(field.condition.field_path)

    verified_conditions: dict[str, str] = {}
    condition_evidence_sha256: str | None = None
    if parents:
        parent_map = {f"condition_{i}": path
                      for i, path in enumerate(sorted(parents))}
        try:
            parent_packet = resolve_verified_form_fields(
                org_id=org_id, case_id=case_id,
                field_to_canonical=parent_map, facts=facts, documents=documents,
                scan_status_by_document=scan_status_by_document)
        except FormMappingBlocked as exc:
            raise FormMappingBlocked("Manifest conditional parent unresolved: " + str(exc)) from exc
        verified_conditions = {
            path: parent_packet.values[name] for name, path in parent_map.items()
        }
        condition_evidence_sha256 = parent_packet.source_sha256

    # A verified affirmative declaration cannot be reconciled with an
    # explicitly empty repeated collection; don't produce a false complete
    # packet just because the caller supplied zero items.
    for section in manifest.sections:
        condition = section.condition
        if (section.repeatable and condition is not None
                and condition.operator == "equals" and condition.expected == "yes"
                and verified_conditions.get(condition.field_path) == "yes"
                and repeats is not None and repeats.get(section.key) == 0):
            raise FormMappingBlocked("Affirmative repeat declaration cannot have zero records")

    try:
        sections = expand_manifest(manifest, verified_conditions, repeats)
    except ValueError as exc:
        raise FormMappingBlocked("Invalid manifest repeat declarations: " + str(exc)) from exc

    # Validate cardinality independently of individual displayed record fields.
    # No active repeat may be truncated by a caller choosing a smaller count.
    count_map: dict[str, str] = {}
    for section in manifest.sections:
        if not section.repeatable:
            continue
        section_state = evaluate_condition(section.condition, verified_conditions)
        if section_state == "unresolved":
            raise FormMappingBlocked("Manifest section applicability/count unresolved")
        count = (repeats or {}).get(section.key)
        if section_state == "inactive":
            if count not in (None, 0):
                raise FormMappingBlocked("Inactive repeat section cannot declare records")
            limit = 0
        else:
            if count is None:
                raise FormMappingBlocked("Manifest section applicability/count unresolved")
            count_map[section.key] = f"repeat_cardinality.{section.key}"
            limit = count
        # Do not silently omit indexed evidence outside the declared collection.
        prefixes = tuple(f"{field.canonical_path}.items." for field in section.fields)
        for fact in facts:
            for prefix in prefixes:
                if not fact.field_path.startswith(prefix):
                    continue
                index = fact.field_path[len(prefix):]
                if index not in {str(i) for i in range(limit)}:
                    raise FormMappingBlocked("Indexed repeat evidence outside declared count")

    cardinality_evidence_sha256: str | None = None
    if count_map:
        try:
            count_packet = resolve_verified_form_fields(
                org_id=org_id, case_id=case_id,
                field_to_canonical=count_map, facts=facts, documents=documents,
                scan_status_by_document=scan_status_by_document)
        except FormMappingBlocked as exc:
            raise FormMappingBlocked("Repeat cardinality evidence unresolved: " + str(exc)) from exc
        for key in count_map:
            if count_packet.values[key] != str((repeats or {})[key]):
                raise FormMappingBlocked("Repeat count disagrees with reviewed cardinality")
        cardinality_evidence_sha256 = count_packet.source_sha256

    field_map: dict[str, str] = {}
    for section in sections:
        if section["state"].startswith("unresolved"):
            raise FormMappingBlocked("Manifest section applicability/count unresolved")
        if section["state"] == "inactive":
            continue
        for field in section["fields"]:
            if field["condition_state"] == "unresolved":
                raise FormMappingBlocked("Manifest field applicability unresolved")
            if field["condition_state"] == "inactive":
                continue
            # Internal deterministic keys, never official PDF control names.
            suffix = ("" if section.get("index") is None
                      else f"__{section['index']}")
            name = f"{section['section']}__{field['key']}{suffix}"
            if name in field_map:
                raise FormMappingBlocked("Duplicate expanded manifest key")
            field_map[name] = field["canonical_path"]
    if not field_map:
        raise FormMappingBlocked("No applicable internal manifest fields")

    resolved = resolve_verified_form_fields(
        org_id=org_id, case_id=case_id, field_to_canonical=field_map,
        facts=facts, documents=documents,
        scan_status_by_document=scan_status_by_document)
    identity = {
        "org_id": str(org_id), "case_id": str(case_id),
        "manifest_sha256": manifest.digest,
        "manifest_version": manifest.manifest_version,
        "form_revision": manifest.form_revision,
        "filing_context": manifest.filing_context,
        "field_to_canonical": field_map,
        "evidence_sha256": resolved.source_sha256,
        "condition_evidence_sha256": condition_evidence_sha256,
        "explicit_repeats": dict(sorted((repeats or {}).items())),
    }
    if cardinality_evidence_sha256 is not None:
        identity["cardinality_evidence_sha256"] = cardinality_evidence_sha256
    digest = sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":")).encode("utf-8")).hexdigest()
    return ManifestEvidencePacket(
        manifest_sha256=manifest.digest,
        manifest_version=manifest.manifest_version,
        form_revision=manifest.form_revision,
        filing_context=manifest.filing_context,
        field_to_canonical=field_map, resolved=resolved,
        snapshot_sha256=digest)
