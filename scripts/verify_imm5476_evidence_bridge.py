"""Research-only smoke test; public blank and fixed fictional facts exclusively."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace as NS
from uuid import UUID, uuid5, NAMESPACE_URL
import xml.etree.ElementTree as ET

from app import imm5476_paid_cicc_poc as poc
from app import imm5476_operation_poc as operations
from app.imm5476_case_preview import CANONICAL_FIELDS, REVIEWED_ON, build_preview
from app.official_template_observation import download_published_blank, OfficialTemplateObservationError


def run(local_blank=None):
    org, cid, did = (UUID(int=i) for i in (1, 2, 3))
    case = NS(org_id=org, id=cid, status="open")
    doc = NS(org_id=org, case_id=cid, id=did, sha256="a"*64)
    pairs = [(path, poc.FICTIONAL_VALUES[key]) for key, path in CANONICAL_FIELDS.items()]
    pairs += [("representation.operation", "appoint"),
              ("representation.representative_type", "paid_cicc")]
    facts = [NS(org_id=org, case_id=cid, id=uuid5(NAMESPACE_URL, path),
                document_id=did, field_path=path, value=value,
                review_status="verified", reviewed_by_sub="fictional-reviewer")
             for path, value in pairs]
    today = date.fromisoformat(REVIEWED_ON)
    report = build_preview(org_id=org, case=case, facts=facts, documents=[doc],
                           scan_status={did:"cleared"}, open_issue_count=0, today=today)
    if local_blank is not None:
        with local_blank.open('rb') as source:
            raw = source.read(12 * 1024 * 1024 + 1)
    else:
        raw = download_published_blank()
    xdp = poc.generate_verified_fictional_xdp(
        raw, org_id=org, case=case, facts=facts, documents=[doc],
        scans={did:"cleared"}, open_issue_count=0,
        expected_snapshot_sha256=report["snapshot_sha256"], today=today)
    dataset = next(iter(ET.fromstring(xdp)))
    assert all(poc.node(dataset, path).text == poc.FICTIONAL_VALUES[key]
               for key, path in poc.TEXT_PATHS.items())
    assert all(poc.node(dataset, path).text == "1" for path in poc.RADIO_PATHS.values())
    assert not (poc.node(dataset, poc.UNPAID).text or "").strip()
    assert all(not (entry.text or "").strip() for entry in dataset.iter()
               if poc._local(entry.tag) in poc.PROTECTED_FIELDS)
    assert sha256(raw).hexdigest() == poc.SOURCE_SHA256
    operation_results = {}
    for operation in operations.OPERATION_EXPORTS:
        operation_xdp = operations.generate_fictional_operation_xdp(raw, operation)
        text, radios = operations.operation_fixture(operation)
        operation_results[operation] = {
            "xdp_sha256": sha256(operation_xdp).hexdigest(),
            "text_fields": len(text), "radio_choices": len(radios),
        }
    assert sha256(raw).hexdigest() == poc.SOURCE_SHA256
    return {"status":"passed", "operation_results": operation_results,
            "source_sha256":sha256(raw).hexdigest(),
            "xdp_sha256":sha256(xdp).hexdigest(), "text_fields":21, "radio_choices":2,
            "fixture_only":True, "historical_review_date":REVIEWED_ON}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-blank", type=Path, help="Previously downloaded public blank; exact pinned hash required")
    args = parser.parse_args()
    output = Path("reports/imm5476-evidence-bridge.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    result = {"status":"failed", "fixture_only":True}
    try:
        result = run(args.local_blank)
    except OfficialTemplateObservationError:
        result["status"] = "official_source_unavailable"
    finally:
        result.update(official_pdf_autofill_supported=False, submission_supported=False)
        output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
