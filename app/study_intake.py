"""Study-permit client intake v1: versioned, source-linked, consent-noted and human reviewed.

This is a preliminary questionnaire, not IMM 1294, IMM 5709, a complete
application, an eligibility determination or advice. Client answers are NEVER
marked verified on submission, and accepting one creates a PENDING CaseFact.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access import OrgAccess, allow, get_org_access
from app.auth import Principal, get_principal
from app.db import get_db
from app.intake_models import StudyIntakeDecision, StudyIntakeSubmission
from app.main import record_event
from app.models import Case, CaseFact
from app.portal import active_grant, db_verified_email
from app.schemas import Role
from app.workspace import insert_fact_with_conflicts, existing_document
from app.portal_models import PortalSubmission
from app.workspace_schemas import FactCreate


SOURCE = "https://www.canada.ca/en/immigration-refugees-citizenship/services/application/application-forms-guides/imm1294.html"
TEMPLATE_VERSION = "study-permit-entry-relationship-2026-11-30-v12"
NOTICE_VERSION = "development-intake-notice-v1"
NOTICE = (
    "ImmigrationOS is an experimental system for fictitious test cases only. "
    "Answers will be stored in the connected practice's development database and "
    "shown to its permitted staff for verification. Submitting does not authorize "
    "external AI processing, establish eligibility, or submit anything to IRCC."
)

client_router = APIRouter(prefix="/api/v1/client/cases/{case_id}/study-intake",
                          tags=["study-permit-client-intake"])
staff_router = APIRouter(prefix="/api/v1/orgs/{org_id}/cases/{case_id}/study-intake",
                         tags=["study-permit-staff-intake"])
STAFF_REVIEW = {Role.owner, Role.admin, Role.consultant}
STAFF_READ = STAFF_REVIEW | {Role.assistant}


@dataclass(frozen=True)
class Question:
    path: str
    label: str
    group: str
    kind: str = "text"
    required: bool = False
    choices: tuple[str, ...] = ()
    condition_path: str | None = None
    condition_value: str | None = None
    source_section: str | None = None


QUESTIONS = (
    Question("identity.given_name", "Given name(s), as on passport", "Identity", required=True),
    Question("identity.family_name", "Family name, as on passport", "Identity", required=True),
    Question("identity.date_of_birth", "Date of birth", "Identity", "date", True),
    Question("identity.citizenship", "Country or territory of citizenship", "Identity", required=True),
    Question("identity.has_other_names", "Have you ever used another name or alias?", "Identity", "choice",
             choices=("yes", "no", "unsure"), source_section="Personal details / Question 2"),
    Question("identity.other_family_name", "Other family name(s) used", "Identity",
             required=True, condition_path="identity.has_other_names", condition_value="yes",
             source_section="Personal details / Question 2"),
    Question("identity.other_given_name", "Other given name(s) used (if any)", "Identity",
             condition_path="identity.has_other_names", condition_value="yes",
             source_section="Personal details / Question 2"),
    Question("identity.passport_number", "Passport / travel document number", "Passport", required=True),
    Question("identity.passport_issue_date", "Passport issue date", "Passport", "date"),
    Question("identity.passport_expiry_date", "Passport expiry date", "Passport", "date"),
    Question("identity.has_national_id", "Do you have a national identity document?", "National identity", "choice",
             choices=("yes", "no", "unsure"), source_section="National identity document / Question 1"),
    Question("identity.national_id_number", "National identity document number", "National identity",
             required=True, condition_path="identity.has_national_id", condition_value="yes",
             source_section="National identity document / Question 2"),
    Question("identity.national_id_country", "Country or territory issuing national identity document", "National identity",
             required=True, condition_path="identity.has_national_id", condition_value="yes",
             source_section="National identity document / Question 3"),
    Question("identity.national_id_issue_date", "National identity document issue date", "National identity", "date",
             condition_path="identity.has_national_id", condition_value="yes",
             source_section="National identity document / Question 4"),
    Question("identity.national_id_expiry_date", "National identity document expiry date", "National identity", "date",
             condition_path="identity.has_national_id", condition_value="yes",
             source_section="National identity document / Question 5"),
    Question("education.institution", "Canadian school / institution name", "Study plans"),
    Question("education.dli_number", "Designated learning institution number", "Study plans"),
    Question("education.program_name", "Proposed course / program", "Study plans"),
    Question("education.program_start_date", "Expected program start date", "Study plans", "date"),
    Question("education.program_end_date", "Expected program end date", "Study plans", "date"),
    Question("education.study_level", "Intended level of study", "Study plans", source_section="Details of Intended Study in Canada / Question 1"),
    Question("education.study_field", "Intended field of study", "Study plans", source_section="Details of Intended Study in Canada / Question 1"),
    Question("education.school_province", "School province or territory", "Study plans", source_section="Details of Intended Study in Canada / Question 1"),
    Question("education.school_city", "School city or town", "Study plans", source_section="Details of Intended Study in Canada / Question 1"),
    Question("education.school_address", "School street address", "Study plans", source_section="Details of Intended Study in Canada / Question 1"),
    Question("education.has_postsecondary", "Have you attended post-secondary education?", "Prior education", "choice", choices=("yes", "no", "unsure"), source_section="Education"),
    Question("education.highest_prior_start_month", "Highest post-secondary study start (YYYY-MM)", "Prior education", "month", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_end_month", "Highest post-secondary study end (YYYY-MM)", "Prior education", "month", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_field", "Highest post-secondary field of study", "Prior education", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_institution", "Highest post-secondary institution", "Prior education", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_city", "Prior institution city", "Prior education", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_country", "Prior institution country or territory", "Prior education", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("education.highest_prior_province", "Prior institution province/state (or reviewed not applicable)", "Prior education", required=True, condition_path="education.has_postsecondary", condition_value="yes", source_section="Education"),
    Question("finance.tuition_cad", "Expected tuition amount (CAD)", "Finances", "money"),
    Question("finance.room_board_cad", "Expected room and board (CAD)", "Finances", "money"),
    Question("finance.other_costs_cad", "Other study expenses (CAD)", "Finances", "money"),
    Question("finance.available_funds_cad", "Available funds for stay (CAD)", "Finances", "money"),
    Question("finance.expenses_paid_by", "Who is paying for expenses?", "Finances", "choice",
             choices=("myself", "parents", "other", "unsure")),
    Question("finance.expenses_payer_details", "Explain who will pay your expenses", "Finances",
             required=True, condition_path="finance.expenses_paid_by", condition_value="other",
             source_section="Details of intended study / Expenses"),
    Question("history.prior_refusal", "Previous visa or permit refusal only (preliminary; broader declaration below)?", "Background", "choice",
             choices=("yes", "no", "unsure")),
    Question("history.prior_refusal_details", "Describe the prior refusal(s)", "Background",
             required=True, condition_path="history.prior_refusal", condition_value="yes"),
    Question("background.unauthorized_stay_study_work",
             "Have you ever overstayed your status or studied/worked in Canada without authorization?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 2a"),
    Question("background.unauthorized_stay_study_work_details",
             "Explain the prior Canadian status, study or work circumstances",
             "Background", required=True,
             condition_path="background.unauthorized_stay_study_work",
             condition_value="yes",
             source_section="Background information / Question 2d"),
    Question("background.refused_denied_removed",
             "Have you ever been refused a visa or permit, denied entry or ordered to leave any country or territory?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 2b"),
    Question("background.refused_denied_removed_details",
             "Describe the refusal, denied entry or removal circumstances",
             "Background", required=True, condition_path="background.refused_denied_removed",
             condition_value="yes", source_section="Background information / Question 2d"),
    Question("background.previous_canadian_application",
             "Have you previously applied to enter or remain in Canada?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 2c"),
    Question("background.previous_canadian_application_details",
             "Explain the previous Canadian application(s)",
             "Background", required=True,
             condition_path="background.previous_canadian_application",
             condition_value="yes",
             source_section="Background information / Question 2d"),
    Question("background.criminal_offence",
             "Have you ever committed, been arrested for, charged with or convicted of an offence in any country?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 3"),
    Question("background.criminal_offence_details",
             "Provide details of the criminal offence, arrest, charge or conviction",
             "Background", required=True,
             condition_path="background.criminal_offence",
             condition_value="yes",
             source_section="Background information / Question 3"),
    Question("background.military_security_service",
             "Have you ever served in the military, militia, civil defence, police or a security organization?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 4"),
    Question("background.military_security_service_details",
             "Provide service dates, countries and organizations",
             "Background", required=True,
             condition_path="background.military_security_service",
             condition_value="yes",
             source_section="Background information / Question 4"),
    Question("background.violent_organization_association",
             "Have you ever been associated with an organization that advocated or engaged in political or religious violence or criminal activity?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 5"),
    Question("background.ill_treatment_or_desecration",
             "Have you ever witnessed or participated in ill treatment of prisoners or civilians, looting or desecration of religious buildings?",
             "Background", "choice", choices=("yes", "no", "unsure"),
             source_section="Background information / Question 6"),
    Question("history.has_previous_relationships",
             "Have you previously been married or in a common-law relationship?",
             "Personal history", "choice", choices=("yes", "no", "unsure"),
             source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.has_foreign_residences",
             "Have you lived in a country or territory other than your citizenship or current residence for more than six months during the previous five years?",
             "Personal history", "choice", choices=("yes", "no", "unsure"),
             source_section="Personal details / Previous countries of residence"),
    Question("identity.birth_city", "City or town of birth", "Identity", "text", source_section="Personal details / Question 5"),
    Question("identity.birth_country", "Country or territory of birth", "Identity", "text", source_section="Personal details / Question 5"),
    Question("identity.has_valid_us_pr_card", "US lawful permanent resident with valid green card", "US permanent residence", "choice", choices=("yes", "no", "unsure"), source_section="US PR Card / Question 1"),
    Question("identity.us_pr_card_number", "US green card document number", "US permanent residence", "text", required=True, condition_path="identity.has_valid_us_pr_card", condition_value="yes", source_section="US PR Card / Question 2"),
    Question("identity.us_pr_card_expiry_date", "US green card expiration date", "US permanent residence", "date", required=True, condition_path="identity.has_valid_us_pr_card", condition_value="yes", source_section="US PR Card / Question 3"),
    Question("language.native", "Native language", "Languages", "text", source_section="Language / Native language"),
    Question("language.communication", "Preferred official language of communication", "Languages", "choice", choices=("english", "french", "both", "neither", "unsure"), source_section="Language / Language of communication"),
    Question("language.has_designated_test", "Taken designated English or French language test", "Languages", "choice", choices=("yes", "no", "unsure"), source_section="Language / Designated test"),
    Question("application.has_correspondence_email", "Use an email for application correspondence", "Correspondence", "choice", choices=("yes", "no", "unsure"), source_section="Contact information / Question 6 (internal applicability)"),
    Question("application.correspondence_email", "Email for application correspondence (representative if appointed)", "Correspondence", "text", required=True, condition_path="application.has_correspondence_email", condition_value="yes", source_section="Contact information / Question 6"),
    Question("application.has_primary_phone", "Provide a primary telephone number", "Correspondence", "choice", choices=("yes", "no", "unsure"), source_section="Contact information / Question 3 (internal applicability)"),
    Question("application.primary_phone_region", "Primary telephone region", "Correspondence", "choice", required=True, condition_path="application.has_primary_phone", condition_value="yes", choices=("canada_us", "other", "unsure"), source_section="Contact information / Question 3"),
    Question("application.primary_phone_type", "Primary telephone type", "Correspondence", "choice", required=True, condition_path="application.has_primary_phone", condition_value="yes", choices=("residence", "cellular", "business", "unsure"), source_section="Contact information / Question 3"),
    Question("application.primary_phone_number", "Primary telephone including country code (digits, optional leading +)", "Correspondence", "text", required=True, condition_path="application.has_primary_phone", condition_value="yes", source_section="Contact information / Question 3"),
    Question("application.mailing.kind", "Mailing address format", "Addresses", "choice", choices=("street", "po_box", "unsure"), source_section="Contact information / Question 1"),
    Question("application.mailing.po_box", "Mailing post office box", "Addresses", "text", required=True, condition_path="application.mailing.kind", condition_value="po_box", source_section="Contact information / Question 1"),
    Question("application.mailing.street_number", "Mailing street number", "Addresses", "text", required=True, condition_path="application.mailing.kind", condition_value="street", source_section="Contact information / Question 1"),
    Question("application.mailing.street_name", "Mailing street name", "Addresses", "text", required=True, condition_path="application.mailing.kind", condition_value="street", source_section="Contact information / Question 1"),
    Question("application.mailing.unit", "Mailing apartment or unit (not_applicable if none)", "Addresses", "text", source_section="Contact information / Question 1"),
    Question("application.mailing.city", "Mailing city or town", "Addresses", "text", source_section="Contact information / Question 1"),
    Question("application.mailing.country", "Mailing country or territory (Canada for IMM5709)", "Addresses", "text", source_section="Contact information / Question 1"),
    Question("application.mailing.region", "Mailing province or state (not_applicable if none)", "Addresses", "text", source_section="Contact information / Question 1"),
    Question("application.mailing.postal_code", "Mailing postal or ZIP code (not_applicable if none)", "Addresses", "text", source_section="Contact information / Question 1"),
    Question("application.residential_same_as_mailing", "Residential address is the same as mailing address", "Addresses", "choice", choices=("yes", "no", "unsure"), source_section="Contact information / Question 2"),
    Question("application.residential.street_number", "Residential street number", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.street_name", "Residential street name", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.unit", "Residential apartment or unit (not_applicable if none)", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.city", "Residential city or town", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.country", "Residential country or territory", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.region", "Residential province or state (not_applicable if none)", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("application.residential.postal_code", "Residential postal or ZIP code (not_applicable if none)", "Addresses", "text", required=True, condition_path="application.residential_same_as_mailing", condition_value="no", source_section="Contact information / Question 2"),
    Question("background.tb_history_or_contact", "Applicant or family pulmonary tuberculosis history, or close TB contact within the last two years", "Health declarations (fictional only)", "choice", choices=("yes", "no", "unsure"), source_section="Background information / Question 1a"),
    Question("background.tb_history_or_contact_details", "TB declaration details and affected family member name, if applicable", "Health declarations (fictional only)", "text", required=True, condition_path="background.tb_history_or_contact", condition_value="yes", source_section="Background information / Question 1c (internal separate follow-up)"),
    Question("background.health_services_beyond_medication", "Physical or mental condition requiring health or social services beyond medication during Canadian stay", "Health declarations (fictional only)", "choice", choices=("yes", "no", "unsure"), source_section="Background information / Question 1b"),
    Question("background.health_services_beyond_medication_details", "Details of health or social services declaration", "Health declarations (fictional only)", "text", required=True, condition_path="background.health_services_beyond_medication", condition_value="yes", source_section="Background information / Question 1c (internal separate follow-up)"),
    Question("identity.marital_status", "Current marital status", "Marital status", "choice", choices=("annulled", "common_law", "divorced", "married", "separated", "single", "widowed", "unsure"), source_section="Personal details / Marital status"),
    Question("identity.current_partner_details_applicable", "Current spouse or common-law details applicable (reviewed)", "Marital status", "choice", choices=("yes", "no", "unsure"), source_section="Personal details / Marital status"),
    Question("identity.current_partner_start_date", "Current marriage or common-law start date", "Marital status", "date", required=True, condition_path="identity.current_partner_details_applicable", condition_value="yes", source_section="Personal details / Marital status"),
    Question("identity.current_partner_family_name", "Current spouse or partner family name", "Marital status", "text", required=True, condition_path="identity.current_partner_details_applicable", condition_value="yes", source_section="Personal details / Marital status"),
    Question("identity.current_partner_given_name", "Current spouse or partner given names", "Marital status", "text", required=True, condition_path="identity.current_partner_details_applicable", condition_value="yes", source_section="Personal details / Marital status"),
    Question("immigration.current_country", "Current country or territory of residence", "Immigration status", "text", source_section="Personal details / Current residence and status"),
    Question("immigration.current_status", "Current immigration status in country of residence", "Immigration status", "choice", choices=("citizen", "permanent_resident", "visitor", "worker", "student", "other", "protected_person", "refugee_claimant", "unsure"), source_section="Personal details / Current residence and status"),
    Question("immigration.current_status_other", "Other status details", "Immigration status", "text", required=True, condition_path="immigration.current_status", condition_value="other", source_section="Personal details / Current residence and status"),
    Question("immigration.current_status_dates_applicable", "Current status or residence dates applicable (reviewed)", "Immigration status", "choice", choices=("yes", "no", "unsure"), source_section="Personal details / Current residence and status"),
    Question("immigration.current_status_from", "Current status or residence start date", "Immigration status", "date", required=True, condition_path="immigration.current_status_dates_applicable", condition_value="yes", source_section="Personal details / Current residence and status"),
    Question("immigration.current_status_to", "Current status or residence end date", "Immigration status", "date", required=True, condition_path="immigration.current_status_dates_applicable", condition_value="yes", source_section="Personal details / Current residence and status"),
    Question("history.previous_partner.family_name", "Former partner family name(s)", "Former relationship (one record)", "text", required=True, condition_path="history.has_previous_relationships", condition_value="yes", source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.previous_partner.given_name", "Former partner given name(s)", "Former relationship (one record)", "text", required=True, condition_path="history.has_previous_relationships", condition_value="yes", source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.previous_partner.date_of_birth", "Former partner date of birth", "Former relationship (one record)", "date", required=True, condition_path="history.has_previous_relationships", condition_value="yes", source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.previous_partner.relationship_type", "Former relationship type", "Former relationship (one record)", "choice", required=True, condition_path="history.has_previous_relationships", condition_value="yes", choices=("married", "common_law", "unsure"), source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.previous_partner.start_date", "Former relationship start date", "Former relationship (one record)", "date", required=True, condition_path="history.has_previous_relationships", condition_value="yes", source_section="Personal details / Previous marriages or common-law relationships"),
    Question("history.previous_partner.end_date", "Former relationship end date", "Former relationship (one record)", "date", required=True, condition_path="history.has_previous_relationships", condition_value="yes", source_section="Personal details / Previous marriages or common-law relationships"),
    Question("immigration.entry.first_date", "Date first entered Canada", "Canadian entry (inside Canada only)", "date", required=True, condition_path="planning.filing_location", condition_value="inside_canada", source_section="IMM5709 / Coming into Canada / Question 1"),
    Question("immigration.entry.first_place", "Place first entered Canada", "Canadian entry (inside Canada only)", "text", required=True, condition_path="planning.filing_location", condition_value="inside_canada", source_section="IMM5709 / Coming into Canada / Question 1"),
    Question("immigration.entry.original_purpose", "Original visit purpose", "Canadian entry (inside Canada only)", "choice", required=True, condition_path="planning.filing_location", condition_value="inside_canada", choices=("business", "tourism", "study", "work", "other", "unsure"), source_section="IMM5709 / Coming into Canada / Question 2"),
    Question("immigration.entry.original_purpose_other", "Other original visit purpose details", "Canadian entry (inside Canada only)", "text", required=True, condition_path="immigration.entry.original_purpose", condition_value="other", source_section="IMM5709 / Coming into Canada / Question 2"),
    Question("immigration.entry.recent_date", "Most recent Canadian entry date", "Canadian entry (inside Canada only)", "date", required=True, condition_path="planning.filing_location", condition_value="inside_canada", source_section="IMM5709 / Coming into Canada / Question 3"),
    Question("immigration.entry.recent_place", "Most recent Canadian entry place", "Canadian entry (inside Canada only)", "text", required=True, condition_path="planning.filing_location", condition_value="inside_canada", source_section="IMM5709 / Coming into Canada / Question 3"),
    Question("immigration.entry.latest_document_number", "Most recent visitor record, study or work permit document number", "Canadian entry (inside Canada only)", "text", required=True, condition_path="planning.filing_location", condition_value="inside_canada", source_section="IMM5709 / Coming into Canada / Question 4"),
    Question("planning.filing_location", "Where do you expect to apply?", "Application", "choice",
             choices=("inside_canada", "outside_canada", "unsure")),
)
QUESTION_BY_PATH = {q.path: q for q in QUESTIONS}


class SubmitAnswers(BaseModel):
    template_version: str = Field(min_length=5, max_length=80)
    acknowledged_notice: bool
    answers: dict[str, str] = Field(min_length=1, max_length=len(QUESTIONS))


class AnswerDecision(BaseModel):
    decision: str = Field(pattern=r"^(accept|dismiss)$")
    document_id: UUID | None = None


def validate_answers(answers: dict[str, str]) -> dict[str, str]:
    """Strict known-field validation; never derive immigration eligibility."""
    normalized = {}
    for path, value in answers.items():
        question = QUESTION_BY_PATH.get(path)
        if question is None:
            raise HTTPException(422, "Questionnaire contains an unsupported field")
        if not isinstance(value, str):
            raise HTTPException(422, "All answer values must be text")
        value = value.strip()
        if len(value) > 300:
            raise HTTPException(422, "Answer exceeds maximum length")
        if not value:
            continue
        if question.kind == "choice" and value not in question.choices:
            raise HTTPException(422, "Invalid option for questionnaire field")
        if question.kind == "date":
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                raise HTTPException(422, "Date must be a valid YYYY-MM-DD") from None
            if parsed.isoformat() != value:
                raise HTTPException(422, "Date must be in canonical YYYY-MM-DD format")
        if question.kind == "month":
            try:
                parsed = date.fromisoformat(value + "-01")
            except ValueError:
                raise HTTPException(422, "Month must be a valid YYYY-MM") from None
            if parsed.isoformat()[:7] != value:
                raise HTTPException(422, "Month must be in canonical YYYY-MM format")
        if path == "application.correspondence_email" and not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value):
            raise HTTPException(422, "Invalid correspondence email syntax")
        if path == "application.primary_phone_number" and not re.fullmatch(r"\+?[0-9]{5,15}", value):
            raise HTTPException(422, "Use telephone digits with optional leading plus")
        if question.kind == "money":
            try:
                number = Decimal(value)
            except InvalidOperation:
                raise HTTPException(422, "Amount must be a number") from None
            if (not number.is_finite() or number < 0 or number > Decimal("999999999")
                    or number.as_tuple().exponent < -2):
                raise HTTPException(422, "Amount must be a finite positive CAD amount")
            value = format(number, "f")
        normalized[path] = value

    from app.entry_relationship_evidence import entry_relationship_conflicts
    if entry_relationship_conflicts(normalized, filing_context=normalized.get("planning.filing_location")):
        raise HTTPException(422, "Review inconsistent entry or former relationship evidence")
    from app.civil_status_evidence import civil_status_conflicts
    if civil_status_conflicts(normalized, filing_context=normalized.get("planning.filing_location")):
        raise HTTPException(422, "Review inconsistent marital or immigration status information")
    from app.address_evidence import address_conflicts
    if address_conflicts(normalized):
        raise HTTPException(422, "Review inconsistent address information")

    # Conditional data is rejected when the predicate is not satisfied. This
    # prevents hidden, stale answers from being submitted accidentally.
    for q in QUESTIONS:
        if q.condition_path is not None:
            active = normalized.get(q.condition_path) == q.condition_value
            if not active and q.path in normalized:
                raise HTTPException(422, "Answer belongs to an inactive conditional question")
    missing = [q.path for q in QUESTIONS if q.required
               and (q.condition_path is None or
                    normalized.get(q.condition_path) == q.condition_value)
               and not normalized.get(q.path)]
    if missing:
        raise HTTPException(422, "Complete required active questionnaire fields before submitting")

    if (normalized.get("history.prior_refusal") == "yes"
            and normalized.get("background.refused_denied_removed") == "no"):
        raise HTTPException(422, "Review contradictory refusal and entry declarations")

    pairs = (("identity.passport_issue_date", "identity.passport_expiry_date"),
             ("identity.national_id_issue_date", "identity.national_id_expiry_date"),
             ("education.program_start_date", "education.program_end_date"),
             ("education.highest_prior_start_month", "education.highest_prior_end_month"))
    for begin, end in pairs:
        if normalized.get(begin) and normalized.get(end) and normalized[begin] > normalized[end]:
            raise HTTPException(422, "An end date precedes its start date")

    return normalized


def questionnaire():
    return {
        "id": "study_permit_preliminary",
        "template_version": TEMPLATE_VERSION,
        "notice_version": NOTICE_VERSION,
        "notice": NOTICE,
        "source_url": SOURCE,
        "not_official_ircc_form": True,
        "submission_supported": False,
        "fields": [{
            "path": q.path, "label": q.label, "group": q.group,
            "kind": q.kind, "required": q.required, "choices": list(q.choices),
            "condition_path": q.condition_path, "condition_value": q.condition_value,
            "source_section": q.source_section
        } for q in QUESTIONS],
    }


def study_case(db: Session, org_id: UUID, case_id: UUID, lock: bool = False):
    # Client portal principals have case SELECT but intentionally no UPDATE.
    # PostgreSQL SELECT ... FOR UPDATE would require broader case privileges.
    # Use a transaction-scoped advisory lock shared by client submissions and
    # consultant decisions; RLS still authorizes the case read independently.
    if lock and db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"),
                   {"key": str(org_id) + ":" + str(case_id)})
    query = select(Case).where(Case.org_id == org_id, Case.id == case_id)
    case = db.scalar(query)
    if case is None:
        raise HTTPException(404, "Matter not found")
    if case.application_type != "study_permit":
        raise HTTPException(409, "This questionnaire is for study permit matters only")
    return case


def latest_for_case(db: Session, org_id: UUID, case_id: UUID):
    return db.scalar(select(StudyIntakeSubmission).where(
        StudyIntakeSubmission.org_id == org_id,
        StudyIntakeSubmission.case_id == case_id
    ).order_by(StudyIntakeSubmission.created_at.desc(),
               StudyIntakeSubmission.id.desc()).limit(1))


def submission_view(row, decisions=None):
    return {
        "id": str(row.id),
        "case_id": str(row.case_id),
        "template_version": row.template_version,
        "submitted_at": row.created_at,
        "answer_sha256": row.answer_sha256,
        "answers": row.answers,
        "decisions": [{
            "field_path": d.field_path, "decision": d.decision,
            "created_fact_id": str(d.created_fact_id) if d.created_fact_id else None,
            "reviewed_by_sub": d.reviewed_by_sub
        } for d in (decisions or [])],
        "not_official_ircc_form": True,
    }


@client_router.get("")
def client_questions(case_id: UUID, response: Response, db: Session = Depends(get_db),
                     principal: Principal = Depends(get_principal)):
    response.headers["Cache-Control"] = "no-store"
    db_verified_email(db, principal)
    grant = active_grant(db, principal, case_id)
    study_case(db, grant.org_id, case_id)
    current = db.scalar(select(StudyIntakeSubmission).where(
        StudyIntakeSubmission.org_id == grant.org_id,
        StudyIntakeSubmission.case_id == case_id,
        StudyIntakeSubmission.created_by_sub == principal.sub
    ).order_by(StudyIntakeSubmission.created_at.desc(),
               StudyIntakeSubmission.id.desc()).limit(1))
    return {
        **questionnaire(),
        "last_submitted_at": current.created_at if current else None,
        "last_submission_id": str(current.id) if current else None,
    }


@client_router.post("/submissions", status_code=201)
def submit_intake(case_id: UUID, payload: SubmitAnswers, response: Response,
                  db: Session = Depends(get_db),
                  principal: Principal = Depends(get_principal)):
    response.headers["Cache-Control"] = "no-store"
    db_verified_email(db, principal)
    grant = active_grant(db, principal, case_id)
    case = study_case(db, grant.org_id, case_id, lock=True)
    if case.status == "closed":
        raise HTTPException(409, "This matter no longer accepts intake")
    if payload.template_version != TEMPLATE_VERSION:
        raise HTTPException(409, "Questionnaire version changed. Reload and resubmit.")
    if payload.acknowledged_notice is not True:
        raise HTTPException(422, "The development data-use notice must be acknowledged")
    answers = validate_answers(payload.answers)
    digest = hashlib.sha256(json.dumps(
        {"version": TEMPLATE_VERSION, "answers": answers},
        ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    submission = StudyIntakeSubmission(
        org_id=grant.org_id, case_id=case_id, created_by_sub=principal.sub,
        template_version=TEMPLATE_VERSION, notice_version=NOTICE_VERSION,
        answers=answers, answer_sha256=digest)
    db.add(submission)
    db.flush()
    from app.access import OrgAccess
    record_event(db, OrgAccess(grant.org_id, principal, Role.viewer),
                 "portal.study_intake_submitted", "study_intake_submission",
                 submission.id, {"template_version": TEMPLATE_VERSION,
                                 "answer_count": len(answers)})
    db.commit()
    return {"id": str(submission.id), "submitted_at": submission.created_at,
            "answer_count": len(answers), "review_status": "awaiting_staff_review",
            "not_official_ircc_form": True}


@staff_router.get("")
def consultant_submissions(org_id: UUID, case_id: UUID, response: Response,
                           db: Session = Depends(get_db),
                           access: OrgAccess = Depends(get_org_access)):
    response.headers["Cache-Control"] = "no-store"
    allow(access, STAFF_READ)
    study_case(db, org_id, case_id)
    rows = db.scalars(select(StudyIntakeSubmission).where(
        StudyIntakeSubmission.org_id == org_id,
        StudyIntakeSubmission.case_id == case_id
    ).order_by(StudyIntakeSubmission.created_at.desc(),
               StudyIntakeSubmission.id.desc()).limit(20)).all()
    if not rows:
        return {"template": questionnaire(), "current_submission_id": None,
                "submissions": []}
    ids = [row.id for row in rows]
    decisions = db.scalars(select(StudyIntakeDecision).where(
        StudyIntakeDecision.org_id == org_id,
        StudyIntakeDecision.case_id == case_id,
        StudyIntakeDecision.submission_id.in_(ids))).all()
    decisions_by_submission = {}
    for decision in decisions:
        decisions_by_submission.setdefault(decision.submission_id, []).append(decision)
    return {
        "template": questionnaire(),
        "current_submission_id": str(rows[0].id),
        "submissions": [submission_view(row, decisions_by_submission.get(row.id, []))
                        for row in rows],
    }


@staff_router.post("/{submission_id}/answers/{field_path}/decide", status_code=201)
def decide_answer(org_id: UUID, case_id: UUID, submission_id: UUID, field_path: str,
                  payload: AnswerDecision, response: Response, db: Session = Depends(get_db),
                  access: OrgAccess = Depends(get_org_access)):
    response.headers["Cache-Control"] = "no-store"
    allow(access, STAFF_REVIEW)
    case = study_case(db, org_id, case_id, lock=True)
    if case.status == "closed":
        raise HTTPException(409, "Closed matter")
    row = db.scalar(select(StudyIntakeSubmission).where(
        StudyIntakeSubmission.org_id == org_id,
        StudyIntakeSubmission.case_id == case_id,
        StudyIntakeSubmission.id == submission_id))
    if row is None:
        raise HTTPException(404, "Submission not found")
    if row.template_version != TEMPLATE_VERSION or row.id != latest_for_case(db, org_id, case_id).id:
        raise HTTPException(409, "Older questionnaire revision is read-only")
    if field_path not in QUESTION_BY_PATH or field_path not in row.answers:
        raise HTTPException(404, "Questionnaire answer not found")
    prior = db.scalar(select(StudyIntakeDecision).where(
        StudyIntakeDecision.org_id == org_id,
        StudyIntakeDecision.submission_id == submission_id,
        StudyIntakeDecision.field_path == field_path))
    if prior is not None:
        raise HTTPException(409, "Answer already decided")
    fact_id = None
    source_id = None
    if payload.document_id is not None:
        if payload.decision != "accept":
            raise HTTPException(422, "Dismissed answers cannot link source documents")
        doc = existing_document(db, org_id, case_id, payload.document_id)
        scan = db.scalar(select(PortalSubmission).where(
            PortalSubmission.org_id == org_id,
            PortalSubmission.case_id == case_id,
            PortalSubmission.document_id == doc.id,
            PortalSubmission.scan_status == "cleared").with_for_update())
        if scan is None:
            raise HTTPException(409, "Source document requires an explicit cleared scan")
        source_id = doc.id
    if payload.decision == "accept":
        # A client-provided answer is not independent documentary evidence:
        # it becomes a PENDING fact, not a verified fact usable for IRCC preflight.
        fact = insert_fact_with_conflicts(db, access, case_id, FactCreate(
            field_path=field_path, value=row.answers[field_path], document_id=source_id,
            source_excerpt="Client questionnaire submission " + str(row.id) +
                           "; pending independent evidence verification"))
        fact_id = fact.id
    decision = StudyIntakeDecision(
        org_id=org_id, case_id=case_id, submission_id=submission_id,
        field_path=field_path, decision=payload.decision,
        created_fact_id=fact_id, reviewed_by_sub=access.principal.sub)
    db.add(decision)
    db.flush()
    record_event(db, access, "study_intake.answer_decided", "study_intake_decision",
                 decision.id, {"decision": payload.decision, "field_path": field_path,
                               "submission_id": str(submission_id)})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Answer decision already exists") from None
    return {"decision": decision.decision, "field_path": decision.field_path,
            "created_fact_id": str(fact_id) if fact_id else None,
            "fact_status": "pending" if fact_id else None,
            "source_document_id": str(source_id) if source_id else None}
