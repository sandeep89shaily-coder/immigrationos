"""Supplemental collection and explicit selection regressions."""
from types import SimpleNamespace as NS
from uuid import uuid4
from app.collection_review import collection_review
from app.supplemental_reconciliation import reconcile, SELECTION_PATH, FORMER_KEYS


def fixture():
    org, case_id, client_id, doc_id = (uuid4() for _ in range(4))
    case = NS(org_id=org,id=case_id,client_id=client_id,status="open")
    doc = NS(org_id=org,case_id=case_id,id=doc_id,sha256="a"*64)
    scans = {doc_id:"cleared"}
    former = NS(org_id=org,client_id=client_id,id=uuid4(),version=1,kind="previous_relationship",
        details={"family_name":"Synthetic","given_name":"Former","date_of_birth":"2000-01-01",
                 "relationship_type":"married","start_date":"2021-01-01","end_date":"2022-01-01"})
    residence = NS(org_id=org,client_id=client_id,id=uuid4(),version=1,kind="foreign_residence",
        details={"country":"Fictionland","status":"student","start_date":"2022-01-01","end_date":"2023-01-01"})
    records = [former,residence]
    facts = []
    def add(path,value):
        facts.append(NS(org_id=org,case_id=case_id,id=uuid4(),field_path=path,value=value,
                        document_id=doc_id,review_status="verified",reviewed_by_sub="fictional"))
    def collections():
        return [collection_review(case=case,kind=kind,records=[r for r in records if r.kind==kind],
             facts=facts,documents=[doc],scans=scans) for kind in ("previous_relationship","foreign_residence")]
    fields = [{"canonical_path":"history.has_previous_relationships","value":"yes","status":"verified_source_value","condition_state":"active"},
              {"canonical_path":"history.has_foreign_residences","value":"yes","status":"verified_source_value","condition_state":"active"}]
    for key in FORMER_KEYS:
        fields.append({"canonical_path":"history.previous_partner."+key,"value":former.details[key],
                       "status":"verified_source_value","condition_state":"active"})
    def report():
        return reconcile(case=case,collections=collections(),records=records,coverage_fields=fields,
                         facts=facts,documents=[doc],scans=scans)
    for row in records:
        for k,v in row.details.items():
            add(f"supplemental.{row.kind}.r_{row.id.hex}.{k}",v)
    for collection in collections():
        add(collection["review_fact_path"],collection["collection_sha256"])
    return former,residence,records,fields,scans,add,report


def test_reviewed_selection_requires_matching_fields_and_current_record_version():
    former,residence,records,fields,scans,add,report = fixture()
    initial = report()
    assert initial["blockers"] == ["previous_relationship_selection_unverified"]
    add(SELECTION_PATH, initial["choices"][0]["value"])
    assert report()["reviewed_internal_selection"]
    assert report()["selected_record_id"] == str(former.id)
    assert not report()["blockers"]
    assert not report()["official_form_supported"]
    fields[-1]["value"] = "2022-02-01"
    assert "previous_relationship_selection_value_mismatch" in report()["blockers"]
    fields[-1]["value"] = former.details["end_date"]
    former.version += 1
    assert "previous_relationship_selection_stale_or_invalid" in report()["blockers"]
    assert "previous_relationship_collection_unreviewed" in report()["blockers"]


def test_negative_declaration_and_uncleared_sources_block_supplemental_review():
    former,residence,records,fields,scans,add,report = fixture()
    add(SELECTION_PATH,report()["choices"][0]["value"])
    assert not report()["blockers"]
    fields[1]["value"] = "no"
    assert "foreign_residence_negative_declaration_records_conflict" in report()["blockers"]
    fields[1]["value"] = "yes"
    scans[next(iter(scans))] = "quarantined"
    assert "foreign_residence_collection_unreviewed" in report()["blockers"]
    assert not report()["reviewed_internal_selection"]


def test_multiple_former_records_invalidate_selection_until_new_review():
    former,residence,records,fields,scans,add,report = fixture()
    add(SELECTION_PATH,report()["choices"][0]["value"])
    assert not report()["blockers"]
    another = NS(**{**vars(former),"id":uuid4(),"details":{**former.details,"given_name":"Other fictional"}})
    records.append(another)
    result = report()
    assert len(result["choices"]) == 2
    assert "previous_relationship_selection_stale_or_invalid" in result["blockers"]
    assert "previous_relationship_collection_unreviewed" in result["blockers"]
    assert not result["reviewed_internal_selection"]
