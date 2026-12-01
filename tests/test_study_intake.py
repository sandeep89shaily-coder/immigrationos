"""Study-permit questionnaire security and review tests (synthetic data only)."""
from uuid import UUID

from sqlalchemy import select

from app.intake_models import StudyIntakeDecision, StudyIntakeSubmission
from app.models import AuditEvent, CaseFact, Membership
from tests.test_portal import case_with_email, claim, invite


SYNTHETIC_ANSWERS = {
    "identity.given_name": "Avery",
    "identity.family_name": "Sample",
    "identity.date_of_birth": "2001-01-02",
    "identity.citizenship": "Fictionland",
    "identity.passport_number": "FICTIONAL-PASSPORT",
    "education.institution": "Test College",
    "education.program_start_date": "2027-09-01",
    "education.program_end_date": "2029-06-01",
    "finance.tuition_cad": "25000",
    "finance.expenses_paid_by": "parents",
    "history.prior_refusal": "unsure",
}


def _client_url(case_id):
    return f"/api/v1/client/cases/{case_id}/study-intake"


def _staff_url(org, case_id):
    return f"/api/v1/orgs/{org}/cases/{case_id}/study-intake"


def _open_client(api, name="questionnaire"):
    client, who, factory = api
    org, case = case_with_email(api, name)
    staff = who["sub"]
    inv = invite(client, org, case)
    assert claim(client, who, inv["invite_token"],
                 sub=name + "-client", email="sample.person@example.test").status_code == 200
    return org, case, staff


def _submit(client, case, fields=None, acknowledged=True, version=None):
    template = client.get(_client_url(case)).json()
    return client.post(_client_url(case) + "/submissions", json={
        "template_version": version or template["template_version"],
        "acknowledged_notice": acknowledged,
        "answers": fields if fields is not None else SYNTHETIC_ANSWERS,
    })


def test_client_questionnaire_and_validation(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-validation")
    schema = client.get(_client_url(case))
    assert schema.status_code == 200, schema.text
    assert schema.json()["not_official_ircc_form"] is True
    assert schema.json()["submission_supported"] is False
    assert len(schema.json()["fields"]) >= 15
    assert _submit(client, case, acknowledged=False).status_code == 422
    assert _submit(client, case, version="obsolete-version").status_code == 409
    assert _submit(client, case, fields={"identity.given_name": "Avery"}).status_code == 422
    assert _submit(client, case, fields={**SYNTHETIC_ANSWERS,
                   "unsupported.private_field": "secret"}).status_code == 422
    assert _submit(client, case, fields={**SYNTHETIC_ANSWERS,
                   "history.prior_refusal": "definitely"}).status_code == 422
    assert _submit(client, case, fields={**SYNTHETIC_ANSWERS,
                   "identity.date_of_birth": "2026-99-99"}).status_code == 422
    assert _submit(client, case, fields={**SYNTHETIC_ANSWERS,
                   "finance.tuition_cad": "-40"}).status_code == 422
    saved = _submit(client, case)
    assert saved.status_code == 201, saved.text
    assert saved.json()["review_status"] == "awaiting_staff_review"
    assert client.get(_client_url(case)).json()["last_submission_id"] == saved.json()["id"]
    with factory() as db:
        row = db.scalar(select(StudyIntakeSubmission).where(
            StudyIntakeSubmission.id == UUID(saved.json()["id"])))
        assert row.answers["identity.passport_number"] == "FICTIONAL-PASSPORT"
        audit = db.scalar(select(AuditEvent).where(
            AuditEvent.action == "portal.study_intake_submitted"))
        assert audit is not None
        assert "FICTIONAL-PASSPORT" not in str(audit.details)
        assert audit.details["answer_count"] == len(SYNTHETIC_ANSWERS)


def test_staff_can_accept_only_latest_and_fact_stays_unverified(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-staff")
    first = _submit(client, case)
    assert first.status_code == 201, first.text
    who["sub"] = staff
    path = _staff_url(org, case)
    listed = client.get(path)
    assert listed.status_code == 200, listed.text
    assert listed.json()["submissions"][0]["answers"]["identity.given_name"] == "Avery"
    response = client.post(path + f"/{first.json()['id']}/answers/identity.given_name/decide",
                           json={"decision": "accept"})
    assert response.status_code == 201, response.text
    fact_id = response.json()["created_fact_id"]
    assert response.json()["fact_status"] == "pending"
    facts = client.get(f"/api/v1/orgs/{org}/cases/{case}/facts").json()
    matched = next(f for f in facts if f["id"] == fact_id)
    assert matched["review_status"] == "pending"
    assert matched["document_id"] is None
    assert first.json()["id"] in matched["source_excerpt"]
    assert client.post(path + f"/{first.json()['id']}/answers/identity.given_name/decide",
                       json={"decision": "accept"}).status_code == 409
    dismissed = client.post(path + f"/{first.json()['id']}/answers/history.prior_refusal/decide",
                            json={"decision": "dismiss"})
    assert dismissed.status_code == 201
    assert dismissed.json()["created_fact_id"] is None
    assert client.get(path).json()["submissions"][0]["decisions"]
    with factory() as db:
        assert db.scalar(select(StudyIntakeDecision).where(
            StudyIntakeDecision.created_fact_id == UUID(fact_id))) is not None


def test_old_submission_requires_fresh_review_and_no_silent_overwrite(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-revision")
    first = _submit(client, case)
    second = _submit(client, case, fields={**SYNTHETIC_ANSWERS,
                                         "identity.given_name": "Different"})
    assert first.status_code == 201 and second.status_code == 201
    who["sub"] = staff
    path = _staff_url(org, case)
    listing = client.get(path).json()
    assert listing["current_submission_id"] == second.json()["id"]
    assert len(listing["submissions"]) == 2
    assert client.post(path + f"/{first.json()['id']}/answers/identity.given_name/decide",
                       json={"decision": "accept"}).status_code == 409
    assert client.post(path + f"/{second.json()['id']}/answers/identity.given_name/decide",
                       json={"decision": "accept"}).status_code == 201
    assert client.post(path + f"/{second.json()['id']}/answers/no.such_field/decide",
                       json={"decision": "accept"}).status_code == 404


def test_case_grants_revocation_and_staff_roles(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-revoke")
    assert _submit(client, case).status_code == 201
    # Staff sees case data, but mere firm viewer cannot ingest an answer.
    who["sub"] = staff
    with factory() as db:
        db.add(Membership(org_id=UUID(org), subject="junior-reviewer",
                          role="assistant", is_active=True))
        db.commit()
    who["sub"] = "junior-reviewer"
    path = _staff_url(org, case)
    listing = client.get(path)
    assert listing.status_code == 404  # Firm membership alone grants no case access.
    # No assistant case grant exists, so signoff is also inaccessible.
    assert client.post(path + "/00000000-0000-4000-8000-000000000001/answers/identity.family_name/decide",
                       json={"decision": "accept"}).status_code == 404
    who["sub"] = "not-a-member"
    assert client.get(path).status_code == 404
    who["sub"] = staff
    grants = client.get(f"/api/v1/orgs/{org}/cases/{case}/portal/grants").json()
    assert len(grants) == 1
    assert client.post(f"/api/v1/orgs/{org}/cases/{case}/portal/grants/{grants[0]['id']}/revoke").status_code == 200
    who.update(sub="questionnaire-revoke-client", email="sample.person@example.test",
               email_verified=True)
    assert client.get(_client_url(case)).status_code == 404
    assert client.post(_client_url(case) + "/submissions", json={
        "template_version": "study-permit-preliminary-intake-2026-11-06",
        "acknowledged_notice": True, "answers": SYNTHETIC_ANSWERS
    }).status_code == 404


def test_other_firm_case_is_hidden_even_with_valid_client_identity(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-first")
    first_sub = _submit(client, case)
    assert first_sub.status_code == 201
    org2, case2 = case_with_email(api, "questionnaire-other")
    assert case2 != case
    # Separate staff account may not see another firm's questionnaire.
    assert client.get(_staff_url(org, case)).status_code == 404
    inv2 = invite(client, org2, case2)
    assert claim(client, who, inv2["invite_token"], sub="second-client",
                 email="sample.person@example.test").status_code == 200
    assert client.get(_client_url(case)).status_code == 404
    assert client.get(_client_url(case2)).status_code == 200


def test_client_submission_invalidates_preflight_and_evidence_review_fingerprint(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-stale-review")
    who["sub"] = staff
    preflight = (f"/api/v1/orgs/{org}/ircc/cases/{case}/forms/IMM1294/"
                 "preflight?filing_context=outside_canada")
    review = (f"/api/v1/orgs/{org}/cases/{case}/reviews/current"
              "?filing_context=outside_canada")
    before_form = client.get(preflight)
    before_review = client.get(review)
    assert before_form.status_code == 200, before_form.text
    assert before_review.status_code == 200, before_review.text
    original_form_sha = before_form.json()["snapshot_sha256"]
    original_review_sha = before_review.json()["case_sha256"]

    who.update(sub="questionnaire-stale-review-client",
               email="sample.person@example.test", email_verified=True)
    saved = _submit(client, case)
    assert saved.status_code == 201, saved.text

    who.update(sub=staff, email=None, email_verified=False)
    after_form = client.get(preflight)
    after_review = client.get(review)
    assert after_form.status_code == 200, after_form.text
    assert after_review.status_code == 200, after_review.text
    assert after_form.json()["snapshot_sha256"] != original_form_sha
    assert after_review.json()["case_sha256"] != original_review_sha
    assert any("questionnaire answers await consultant decisions" in reason.lower()
               for reason in after_form.json()["blockers"])


def test_prior_refusal_requires_details_only_when_yes(api):
    from app.study_intake import validate_answers, questionnaire
    from fastapi import HTTPException
    schema = questionnaire()
    details = next(q for q in schema["fields"]
                   if q["path"] == "history.prior_refusal_details")
    assert details["condition_path"] == "history.prior_refusal"
    assert details["condition_value"] == "yes"
    assert details["required"] is True
    yes = {**SYNTHETIC_ANSWERS, "history.prior_refusal": "yes"}
    try:
        validate_answers(yes)
        assert False, "A prior refusal with no details cannot be accepted"
    except HTTPException as exc:
        assert exc.status_code == 422
    accepted = validate_answers({
        **yes, "history.prior_refusal_details": "Fictional refusal in 2023"})
    assert accepted["history.prior_refusal_details"] == "Fictional refusal in 2023"
    for answer in ("no", "unsure"):
        try:
            validate_answers({
                **SYNTHETIC_ANSWERS, "history.prior_refusal": answer,
                "history.prior_refusal_details": "Stale hidden detail"})
            assert False, "Hidden details must not survive a condition change"
        except HTTPException as exc:
            assert exc.status_code == 422
    assert "history.prior_refusal_details" not in validate_answers(SYNTHETIC_ANSWERS)


def test_versioned_client_conditional_submission_and_review(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-condition")
    yes = {**SYNTHETIC_ANSWERS, "history.prior_refusal": "yes"}
    assert _submit(client, case, fields=yes).status_code == 422
    saved = _submit(client, case, fields={
        **yes, "history.prior_refusal_details": "Fictional permit refused in 2024"})
    assert saved.status_code == 201, saved.text
    who["sub"] = staff
    staff_url = _staff_url(org, case)
    result = client.post(
        staff_url + f"/{saved.json()['id']}/answers/history.prior_refusal_details/decide",
        json={"decision": "accept"})
    assert result.status_code == 201, result.text
    assert result.json()["fact_status"] == "pending"


def test_source_anchored_alias_and_national_id_branch_validation(api):
    from app.study_intake import validate_answers, questionnaire, TEMPLATE_VERSION
    from fastapi import HTTPException
    client, who, factory = api
    org, case, staff = _open_client(api, "expanded-questionnaire-validation")
    schema = client.get(_client_url(case)).json()
    assert schema["template_version"] == TEMPLATE_VERSION
    assert len(schema["fields"]) == 102
    for path in ("identity.other_family_name", "identity.national_id_number",
                 "identity.national_id_country", "finance.expenses_payer_details"):
        q=next(f for f in schema["fields"] if f["path"]==path)
        assert q["required"] is True
        assert q["condition_path"] and q["condition_value"]
        assert q["source_section"]

    def rejected(extras):
        try:
            validate_answers({**SYNTHETIC_ANSWERS, **extras})
        except HTTPException as error:
            assert error.status_code == 422
        else:
            assert False, "Invalid conditional questionnaire accepted"

    rejected({"identity.has_other_names":"yes"})
    rejected({"identity.has_other_names":"no", "identity.other_family_name":"Stale"})
    rejected({"identity.has_national_id":"yes",
              "identity.national_id_country":"Fictionland"})
    rejected({"identity.has_national_id":"no", "identity.national_id_number":"hidden"})
    rejected({"finance.expenses_paid_by":"other"})
    rejected({"finance.expenses_paid_by":"myself",
              "finance.expenses_payer_details":"stale"})
    rejected({"finance.expenses_paid_by":"other",
              "finance.expenses_payer_details":" "})
    rejected({"identity.has_national_id":"yes",
              "identity.national_id_number":"TEST123",
              "identity.national_id_country":"Fictionland",
              "identity.national_id_issue_date":"2028-10-01",
              "identity.national_id_expiry_date":"2028-01-01"})
    rejected({"finance.tuition_cad":"15.123"})
    complete={**SYNTHETIC_ANSWERS,
              "identity.has_other_names":"yes",
              "identity.other_family_name":"Former",
              "identity.other_given_name":"Synthetic",
              "identity.has_national_id":"yes",
              "identity.national_id_number":"FICTION-123",
              "identity.national_id_country":"Fictionland",
              "identity.national_id_issue_date":"2024-01-01",
              "identity.national_id_expiry_date":"2030-01-01",
              "finance.expenses_paid_by":"other",
              "finance.expenses_payer_details":"Synthetic scholarship sponsor"}
    assert len(validate_answers(complete)) == len(complete)
    saved = _submit(client, case, fields=complete)
    assert saved.status_code == 201, saved.text
    who.update(sub=staff, email=None, email_verified=False)
    reviewed=client.post(_staff_url(org, case)+f"/{saved.json()['id']}/answers/identity.national_id_number/decide",
                         json={"decision":"accept"})
    assert reviewed.status_code == 201, reviewed.text
    assert reviewed.json()["fact_status"]=="pending"
    assert client.get(_staff_url(org, case)).json()["submissions"][0]["answers"]["identity.other_family_name"]=="Former"


def test_unsure_parent_does_not_activate_or_clear_subquestions():
    from app.study_intake import validate_answers
    answer=validate_answers({**SYNTHETIC_ANSWERS,
                             "identity.has_other_names":"unsure",
                             "identity.has_national_id":"unsure"})
    assert answer["identity.has_other_names"]=="unsure"
    assert "identity.other_family_name" not in answer
    assert "identity.national_id_number" not in answer


def test_official_background_declarations_and_inactive_details(api):
    from app.study_intake import validate_answers, questionnaire, TEMPLATE_VERSION
    from fastapi import HTTPException
    client, who, factory = api
    org, case, staff = _open_client(api, "background-declaration-case")
    schema=client.get(_client_url(case)).json()
    assert schema["template_version"] == TEMPLATE_VERSION
    assert len(schema["fields"]) == 102
    controls = [
        "background.unauthorized_stay_study_work",
        "background.previous_canadian_application",
        "background.criminal_offence",
        "background.military_security_service",
        "background.violent_organization_association",
        "background.ill_treatment_or_desecration",
    ]
    for key in controls:
        field=next(q for q in schema["fields"] if q["path"]==key)
        assert field["kind"]=="choice"
        assert field["source_section"].startswith("Background information")
        assert field["choices"]==["yes","no","unsure"]
    base={**SYNTHETIC_ANSWERS, **{key:"no" for key in controls}}
    assert validate_answers(base)==base
    assert _submit(client,case,fields=base).status_code == 201
    for key in controls[:4]:
        detail=key+"_details"
        if key=="background.unauthorized_stay_study_work":
            detail="background.unauthorized_stay_study_work_details"
        q=next(row for row in schema["fields"] if row["path"]==detail)
        assert q["required"] is True and q["condition_value"]=="yes"
        try:
            validate_answers({**base,key:"yes"})
        except HTTPException as exc:
            assert exc.status_code == 422
        else:
            assert False, "Missing mandatory detail accepted"
        try:
            validate_answers({**base,detail:"Should be hidden"})
        except HTTPException as exc:
            assert exc.status_code == 422
        else:
            assert False, "Stale hidden answer accepted"
        assert validate_answers({**base,key:"yes",
                                 detail:"Fictional context supplied for professional review"})[detail]
    positive={**base,
        "background.previous_canadian_application":"yes",
        "background.previous_canadian_application_details":"Test study permit in 2020",
        "background.military_security_service":"yes",
        "background.military_security_service_details":"Fictional voluntary unit 2018-2019"}
    submitted=_submit(client,case,fields=positive)
    assert submitted.status_code==201,submitted.text
    who.update(sub=staff,email=None,email_verified=False)
    result=client.post(_staff_url(org,case)+f"/{submitted.json()['id']}/answers/background.military_security_service_details/decide",
        json={"decision":"accept"})
    assert result.status_code==201,result.text
    assert result.json()["fact_status"]=="pending"
    assert result.json()["created_fact_id"]


def test_accept_answer_cleared_source_is_optional_and_case_scoped(api):
    from tests.test_application_package import add_pdf
    from app.portal_models import DocumentRequest, PortalSubmission
    client, who, factory = api
    org, case, staff = _open_client(api, "questionnaire-source")
    submission = _submit(client, case)
    assert submission.status_code == 201, submission.text
    who["sub"] = staff
    root = _staff_url(org, case) + f"/{submission.json()['id']}/answers/identity.given_name/decide"
    doc = add_pdf(api, org, case)
    assert client.post(root, json={"decision": "accept", "document_id": doc}).status_code == 409
    assert client.post(root, json={"decision": "dismiss", "document_id": doc}).status_code == 422
    assert client.post(root, json={"decision": "accept", "document_id":
                                  "00000000-0000-4000-8000-000000000001"}).status_code == 404
    with factory() as db:
        assert db.query(StudyIntakeDecision).count() == 0
        assert db.query(CaseFact).count() == 0
        req = DocumentRequest(org_id=UUID(org), case_id=UUID(case),
                              title="Fictional source", document_type="passport",
                              status="received", created_by_sub=staff)
        db.add(req)
        db.flush()
        db.add(PortalSubmission(org_id=UUID(org), case_id=UUID(case),
                                request_id=req.id, document_id=UUID(doc),
                                uploaded_by_sub="fictional-client", scan_status="cleared"))
        db.commit()
    accepted = client.post(root, json={"decision": "accept", "document_id": doc})
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["fact_status"] == "pending"
    assert accepted.json()["source_document_id"] == doc
    with factory() as db:
        fact = db.get(CaseFact, UUID(accepted.json()["created_fact_id"]))
        assert fact.document_id == UUID(doc)
        assert fact.review_status == "pending"
        assert fact.reviewed_by_sub is None
    assert client.post(root, json={"decision": "accept", "document_id": doc}).status_code == 409


def test_broader_refusal_declaration_requires_details_and_cannot_contradict_legacy():
    from app.study_intake import validate_answers
    from fastapi import HTTPException
    import pytest
    values = {**SYNTHETIC_ANSWERS, "history.prior_refusal": "yes",
              "history.prior_refusal_details": "Fictional visa refusal"}
    with pytest.raises(HTTPException):
        validate_answers({**values, "background.refused_denied_removed": "no"})
    with pytest.raises(HTTPException):
        validate_answers({**values, "background.refused_denied_removed": "yes"})
    accepted = validate_answers({**values, "background.refused_denied_removed": "yes",
        "background.refused_denied_removed_details": "Fictional visa refusal and entry history"})
    assert accepted["background.refused_denied_removed"] == "yes"


def test_prior_education_questionnaire_months_and_required_details():
    from app.study_intake import validate_answers
    from fastapi import HTTPException
    import pytest
    base = {**SYNTHETIC_ANSWERS, "education.has_postsecondary": "yes"}
    with pytest.raises(HTTPException):
        validate_answers(base)
    complete = {**base, "education.highest_prior_start_month": "2019-09",
                "education.highest_prior_end_month": "2023-06",
                "education.highest_prior_field": "Fictional engineering",
                "education.highest_prior_institution": "Fictional university",
                "education.highest_prior_city": "Example city",
                "education.highest_prior_country": "Fictionland",
                "education.highest_prior_province": "Example province"}
    assert validate_answers(complete)["education.highest_prior_start_month"] == "2019-09"
    for changes in ({"education.highest_prior_start_month": "2019-13"},
                    {"education.highest_prior_end_month": "2018-06"},
                    {"education.has_postsecondary": "no"}):
        with pytest.raises(HTTPException):
            validate_answers({**complete, **changes})


def test_contact_intake_conditional_values_and_syntax():
    from app.study_intake import validate_answers
    from fastapi import HTTPException
    import pytest
    base = {**SYNTHETIC_ANSWERS, "application.has_correspondence_email":"yes",
            "application.has_primary_phone":"yes", "identity.has_valid_us_pr_card":"no"}
    with pytest.raises(HTTPException):
        validate_answers(base)
    complete = {**base, "application.correspondence_email":"fixture@example.test",
                "application.primary_phone_number":"+14165550100",
                "application.primary_phone_region":"canada_us", "application.primary_phone_type":"cellular"}
    assert validate_answers(complete)["application.correspondence_email"] == "fixture@example.test"
    for changes in ({"application.correspondence_email":"invalid"},
                    {"application.primary_phone_number":"bad-number"},
                    {"application.has_correspondence_email":"no"},
                    {"identity.has_valid_us_pr_card":"yes"}):
        with pytest.raises(HTTPException):
            validate_answers({**complete, **changes})


def test_health_declarations_independent_followups_and_noncacheable_review(api):
    client, who, factory = api
    org, case, staff = _open_client(api, "health-fixture")
    base = {**SYNTHETIC_ANSWERS, "background.tb_history_or_contact": "yes",
            "background.health_services_beyond_medication": "yes"}
    assert client.get(_client_url(case)).headers["Cache-Control"] == "no-store"
    assert _submit(client, case, fields=base).status_code == 422
    one = {**base, "background.tb_history_or_contact_details": "Fictional TB follow-up only"}
    assert _submit(client, case, fields=one).status_code == 422
    both = {**one, "background.health_services_beyond_medication_details": "Fictional services follow-up only"}
    assert _submit(client, case, fields={**both, "background.tb_history_or_contact":"no"}).status_code == 422
    saved = _submit(client, case, fields=both)
    assert saved.status_code == 201, saved.text
    assert saved.headers["Cache-Control"] == "no-store"
    assert "Fictional TB follow-up only" not in saved.text
    who["sub"] = staff
    review = client.get(_staff_url(org, case))
    assert review.status_code == 200, review.text
    assert review.headers["Cache-Control"] == "no-store"
    assert "Fictional TB follow-up only" in review.text
    decision = client.post(_staff_url(org, case) + f"/{saved.json()['id']}/answers/background.tb_history_or_contact_details/decide",
                           json={"decision":"accept"})
    assert decision.status_code == 201, decision.text
    assert decision.headers["Cache-Control"] == "no-store"
    assert decision.json()["fact_status"] == "pending"
    with factory() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.org_id == UUID(org))).all()
        assert all("Fictional TB follow-up only" not in str(e.details) for e in events)
        assert all("Fictional services follow-up only" not in str(e.details) for e in events)
