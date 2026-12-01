"""Immutable internal form schemas with safe conditions and repeated sections.

These are authored *preparation* manifests, never official IRCC PDF field
inventories. Conditions use three-valued logic: unknown is not false.
No user-defined expressions or Python evaluation.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Mapping

from app.ircc_registry import ObservedForm, REGISTRY

_PATH = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$")
_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_ALLOWED = {"equals", "not_equals"}
MAX_REPEATS = 20


@dataclass(frozen=True)
class Condition:
    field_path: str
    operator: str
    expected: str

    def __post_init__(self):
        if not _PATH.fullmatch(self.field_path) or self.operator not in _ALLOWED:
            raise ValueError("Unapproved condition")
        if not isinstance(self.expected, str) or not self.expected or len(self.expected) > 128:
            raise ValueError("Invalid condition expected value")


@dataclass(frozen=True)
class FieldDefinition:
    key: str
    label: str
    canonical_path: str
    required: bool = True
    condition: Condition | None = None
    source_url: str | None = None
    source_section: str | None = None

    def __post_init__(self):
        if (self.source_url is None) != (self.source_section is None):
            raise ValueError("Source URL and section must be provided together")
        if self.source_url is not None and (
            not self.source_url.startswith("https://www.canada.ca/") or
            not self.source_section or len(self.source_section) > 140
        ):
            raise ValueError("Only source-traceable IRCC guidance is supported")
        if not _ID.fullmatch(self.key) or not self.label.strip():
            raise ValueError("Invalid field definition")
        if not _PATH.fullmatch(self.canonical_path):
            raise ValueError("Invalid canonical field path")


@dataclass(frozen=True)
class SectionDefinition:
    key: str
    title: str
    fields: tuple[FieldDefinition, ...]
    repeatable: bool = False
    condition: Condition | None = None

    def __post_init__(self):
        if not _ID.fullmatch(self.key) or not self.title.strip() or not self.fields:
            raise ValueError("Invalid section")
        keys = [field.key for field in self.fields]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate field key in section")


@dataclass(frozen=True)
class FormManifest:
    code: str
    form_revision: str
    manifest_version: str
    filing_context: str
    sections: tuple[SectionDefinition, ...]
    entire_form_inventoried: bool = False

    def __post_init__(self):
        if self.entire_form_inventoried:
            raise ValueError("Internal manifests cannot assert official full coverage")
        if not self.sections or len({x.key for x in self.sections}) != len(self.sections):
            raise ValueError("Duplicate or missing section")
        if not self.form_revision or not self.manifest_version or not self.filing_context:
            raise ValueError("Missing revision or filing context")

    def serializable(self) -> dict:
        return {
            "code": self.code, "form_revision": self.form_revision,
            "manifest_version": self.manifest_version, "filing_context": self.filing_context,
            "entire_form_inventoried": False,
            "sections": [
                {"key": section.key, "title": section.title,
                 "repeatable": section.repeatable,
                 "condition": condition_json(section.condition),
                 "fields": [
                     {"key": field.key, "label": field.label,
                      "canonical_path": field.canonical_path,
                      "required": field.required,
                      "condition": condition_json(field.condition),
                      "source_url": field.source_url,
                      "source_section": field.source_section}
                     for field in section.fields]}
                for section in self.sections],
        }

    @property
    def digest(self) -> str:
        return sha256(json.dumps(self.serializable(), sort_keys=True,
                                 separators=(",", ":")).encode("utf-8")).hexdigest()


def condition_json(condition: Condition | None) -> dict | None:
    return ({"field_path": condition.field_path,
             "operator": condition.operator, "expected": condition.expected}
            if condition is not None else None)


def evaluate_condition(condition: Condition | None, verified_values: Mapping[str, str]) -> str:
    """Return active, inactive or unresolved. Missing/conflicted facts are unresolved."""
    if condition is None:
        return "active"
    value = verified_values.get(condition.field_path)
    if value is None or value.strip().lower() == "unsure":
        return "unresolved"
    matched = value == condition.expected
    if condition.operator == "not_equals":
        matched = not matched
    return "active" if matched else "inactive"


def expand_manifest(manifest: FormManifest, verified_values: Mapping[str, str],
                    repeats: Mapping[str, int] | None = None) -> list[dict]:
    """Explicit repeat counts only: absent count is unresolved, never presumed zero.

    Repeat suffixes use .items.<index> for internal canonical paths, and do not
    claim the official IRCC XFA/PDF naming convention.
    """
    repeats = repeats or {}
    unknown = set(repeats) - {s.key for s in manifest.sections if s.repeatable}
    if unknown:
        raise ValueError("Unexpected repeat section")
    rows = []
    for section in manifest.sections:
        section_state = evaluate_condition(section.condition, verified_values)
        if section.repeatable:
            # Validate supplied counts even when a conditional section is hidden;
            # malformed inputs must never be silently accepted.
            count = repeats.get(section.key)
            if count is not None and (type(count) is not int or count < 0 or count > MAX_REPEATS):
                raise ValueError("Repeat count out of bounds")
            # A verified-negative parent makes the whole section inapplicable.
            # Do not demand a count for an inapplicable section. Conversely,
            # an unknown parent must remain unresolved even with count=0.
            if section_state != "active":
                rows.append({"section": section.key, "state": section_state, "fields": []})
                continue
            if count is None:
                rows.append({"section": section.key, "state": "unresolved_repeat_count",
                             "fields": []})
                continue
            indices = range(count)
        else:
            indices = (None,)
        for index in indices:
            fields = []
            for field in section.fields:
                field_state = evaluate_condition(field.condition, verified_values)
                state = section_state if section_state != "active" else field_state
                path = (field.canonical_path if index is None else
                        f"{field.canonical_path}.items.{index}")
                fields.append({"key": field.key, "label": field.label,
                               "canonical_path": path, "required": field.required,
                               "condition_state": state,
                               "source_url": field.source_url,
                               "source_section": field.source_section})
            rows.append({"section": section.key, "index": index,
                         "state": section_state, "fields": fields})
    return rows


def observed_subset_manifest(source: ObservedForm) -> FormManifest:
    fields = tuple(FieldDefinition(
        key=f"observed_{i}", label=label, canonical_path=path)
        for i, (label, path) in enumerate(source.preview_fields, start=1))
    return FormManifest(
        code=source.code, form_revision=source.revision_label,
        manifest_version="internal-preview-v1", filing_context=source.filing_context,
        sections=(SectionDefinition("observed", "Observed internal preview fields", fields),))


# Questions listed in both official IMM1294 and IMM5709 instruction pages.
# These identifiers are *internal* canonical paths, not observed XFA field IDs.
# Optional here means the software has not established the conditional rules for
# every applicant; it does not override the form's instructions.
GUIDED_FIELDS: tuple[tuple[str, str, str, str], ...] = (
    ("passport_issued_by", "Passport issuing country or territory",
     "identity.passport_issuing_country", "Passport / Question 2"),
    ("passport_issue_date", "Passport issue date",
     "identity.passport_issue_date", "Passport / Question 3"),
    ("passport_expiry_date", "Passport expiry date",
     "identity.passport_expiry_date", "Passport / Question 4"),
    ("institution_dli", "Designated Learning Institution number",
     "education.dli_number", "Details of Intended Study in Canada / Question 2"),
    ("study_from", "Expected study start date",
     "education.program_start_date", "Details of Intended Study in Canada / Question 3"),
    ("study_to", "Expected study end date",
     "education.program_end_date", "Details of Intended Study in Canada / Question 3"),
    ("tuition_cad", "Expected tuition in Canadian dollars",
     "finance.tuition_cad", "Details of Intended Study in Canada / Question 4"),
    ("available_funds_cad", "Available funds in Canadian dollars",
     "finance.available_funds_cad", "Details of Intended Study in Canada / Question 5"),
)


# Cross-checked against Personal details and National identity document
# instructions on BOTH IMM1294 and IMM5709. Source labels are per-form because
# the former relationship question number differs (1294 Q11, 5709 Q10).
# These are questionnaire-level canonical paths, NOT official XFA control IDs.
CONDITIONAL_GUIDED_FIELDS: tuple[tuple[str, str, str, str, str | None], ...] = (
    ("alias_flag", "Other name/alias ever used", "identity.has_other_names",
     "Personal details / Question 2", None),
    ("alias_family", "Other family name(s)", "identity.other_family_name",
     "Personal details / Question 2", "identity.has_other_names"),
    ("alias_given", "Other given name(s)", "identity.other_given_name",
     "Personal details / Question 2", "identity.has_other_names"),
    ("national_id_flag", "Has national identity document", "identity.has_national_id",
     "National identity document / Question 1", None),
    ("national_id_number", "National ID document number", "identity.national_id_number",
     "National identity document / Question 2", "identity.has_national_id"),
    ("national_id_country", "National ID issuing country", "identity.national_id_country",
     "National identity document / Question 3", "identity.has_national_id"),
    ("national_id_issued", "National ID issue date", "identity.national_id_issue_date",
     "National identity document / Question 4", "identity.has_national_id"),
    ("national_id_expires", "National ID expiry date", "identity.national_id_expiry_date",
     "National identity document / Question 5", "identity.has_national_id"),
    ("prior_relationship_flag", "Previous marriage/common-law relationship",
     "history.has_previous_relationships", "Personal details / Previous relationships", None),
    ("prior_residence_flag", "Other countries of residence, prior five years",
     "history.has_foreign_residences", "Personal details / Question 8", None),
)


def guided_subset_manifest(source: ObservedForm) -> FormManifest:
    observed = observed_subset_manifest(source)
    guided = SectionDefinition(
        key="ircc_guided_extra",
        title="Additional independently checked IRCC instruction questions",
        fields=tuple(FieldDefinition(
            key=key, label=label, canonical_path=path,
            required=False, source_url=source.ircc_source_url,
            source_section=section
        ) for key, label, path, section in GUIDED_FIELDS))
    extra = SectionDefinition(
        key="ircc_guided_conditional",
        title="Official guidance questions with explicit applicability checks",
        fields=tuple(FieldDefinition(
            key=key, label=label, canonical_path=path, required=False,
            condition=(Condition(parent, "equals", "yes") if parent else None),
            source_url=source.ircc_source_url,
            source_section=(("Personal details / Question 11" if source.code == "IMM1294"
                             else "Personal details / Question 10")
                            if key == "prior_relationship_flag" else section),
        ) for key, label, path, section, parent in CONDITIONAL_GUIDED_FIELDS))
    finance = SectionDefinition(
        key="ircc_study_financing", title="Study costs and funding sources",
        fields=(
            FieldDefinition("room_board", "Room and board (CAD)", "finance.room_board_cad",
                            source_url=source.ircc_source_url,
                            source_section="Details of Intended Study in Canada / Question 4"),
            FieldDefinition("other_costs", "Other study costs (CAD)", "finance.other_costs_cad",
                            source_url=source.ircc_source_url,
                            source_section="Details of Intended Study in Canada / Question 4"),
            FieldDefinition("payer", "Person responsible for expenses", "finance.expenses_paid_by",
                            source_url=source.ircc_source_url,
                            source_section="Details of Intended Study in Canada / Question " +
                                ("6" if source.code == "IMM1294" else "5")),
            FieldDefinition("payer_details", "Other funding source details", "finance.expenses_payer_details",
                            condition=Condition("finance.expenses_paid_by", "equals", "other"),
                            source_url=source.ircc_source_url,
                            source_section="Details of Intended Study in Canada / Question " +
                                ("6" if source.code == "IMM1294" else "5")),
        ))
    # Independent internal paths for the broader Q2b declaration: the legacy
    # refusal-only question cannot establish that entry/removal events are absent.
    background_fields = (
        ("unauthorized", "Prior unauthorized Canadian stay, study or work", "background.unauthorized_stay_study_work", "2a", None),
        ("unauthorized_details", "Details of prior status or authorization circumstances", "background.unauthorized_stay_study_work_details", "2d", "background.unauthorized_stay_study_work"),
        ("refusal_entry_removal", "Prior refusal, denied entry or removal order", "background.refused_denied_removed", "2b", None),
        ("refusal_entry_removal_details", "Details of refusal, denied entry or removal order", "background.refused_denied_removed_details", "2d", "background.refused_denied_removed"),
        ("prior_application", "Prior application to enter or remain in Canada", "background.previous_canadian_application", "2c", None),
        ("prior_application_details", "Details of previous Canadian applications", "background.previous_canadian_application_details", "2d", "background.previous_canadian_application"),
        ("criminal", "Criminal offence, arrest, charge or conviction declaration", "background.criminal_offence", "3", None),
        ("criminal_details", "Criminal declaration follow-up details", "background.criminal_offence_details", "3 (internal follow-up)", "background.criminal_offence"),
        ("service", "Military, police or security service declaration", "background.military_security_service", "4", None),
        ("service_details", "Service dates, countries and organizations", "background.military_security_service_details", "4", "background.military_security_service"),
        ("association", "Association with violent or criminal organization declaration", "background.violent_organization_association", "5", None),
        ("ill_treatment", "Witnessed or participated in ill treatment or desecration declaration", "background.ill_treatment_or_desecration", "6", None),
    )
    background = SectionDefinition(
        "ircc_background", "Background declarations and professional follow-up",
        tuple(FieldDefinition(key, label, path,
            condition=Condition(parent, "equals", "yes") if parent else None,
            source_url=source.ircc_source_url,
            source_section="Background information / Question " + section)
            for key, label, path, section, parent in background_fields))
    intended = SectionDefinition("ircc_intended_study", "Intended study and school location", (
        FieldDefinition("study_level", "Intended level of study", "education.study_level", source_url=source.ircc_source_url, source_section="Details of Intended Study in Canada / Question 1"),
        FieldDefinition("study_field", "Intended field of study", "education.study_field", source_url=source.ircc_source_url, source_section="Details of Intended Study in Canada / Question 1"),
        FieldDefinition("school_province", "School province or territory", "education.school_province", source_url=source.ircc_source_url, source_section="Details of Intended Study in Canada / Question 1"),
        FieldDefinition("school_city", "School city or town", "education.school_city", source_url=source.ircc_source_url, source_section="Details of Intended Study in Canada / Question 1"),
        FieldDefinition("school_address", "School street address", "education.school_address", source_url=source.ircc_source_url, source_section="Details of Intended Study in Canada / Question 1"),
    ))
    prior = SectionDefinition("ircc_prior_education", "Highest post-secondary education", (
        FieldDefinition("prior_education_flag", "Prior post-secondary education", "education.has_postsecondary", source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_from", "Highest post-secondary study start (YYYY-MM)", "education.highest_prior_start_month", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_to", "Highest post-secondary study end (YYYY-MM)", "education.highest_prior_end_month", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_field", "Highest post-secondary field of study", "education.highest_prior_field", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_school", "Highest post-secondary institution", "education.highest_prior_institution", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_city", "Prior institution city", "education.highest_prior_city", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_country", "Prior institution country or territory", "education.highest_prior_country", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
        FieldDefinition("prior_province", "Prior institution province/state (or reviewed not applicable)", "education.highest_prior_province", condition=Condition("education.has_postsecondary", "equals", "yes"), source_url=source.ircc_source_url, source_section="Education"),
    ))
    personal = SectionDefinition("ircc_personal_contact", "Birthplace, US residence, language and correspondence", (
        FieldDefinition("birth_city", "City or town of birth", "identity.birth_city", source_url=source.ircc_source_url, source_section="Personal details / Question 5"),
        FieldDefinition("birth_country", "Country or territory of birth", "identity.birth_country", source_url=source.ircc_source_url, source_section="Personal details / Question 5"),
        FieldDefinition("us_pr_flag", "US lawful permanent resident with valid green card", "identity.has_valid_us_pr_card", source_url=source.ircc_source_url, source_section="US PR Card / Question 1"),
        FieldDefinition("us_pr_number", "US green card document number", "identity.us_pr_card_number", condition=Condition("identity.has_valid_us_pr_card", "equals", "yes"), source_url=source.ircc_source_url, source_section="US PR Card / Question 2"),
        FieldDefinition("us_pr_expiry", "US green card expiration date", "identity.us_pr_card_expiry_date", condition=Condition("identity.has_valid_us_pr_card", "equals", "yes"), source_url=source.ircc_source_url, source_section="US PR Card / Question 3"),
        FieldDefinition("native_language", "Native language", "language.native", source_url=source.ircc_source_url, source_section="Language / Native language"),
        FieldDefinition("communication", "Preferred official language of communication", "language.communication", source_url=source.ircc_source_url, source_section="Language / Language of communication"),
        FieldDefinition("test_flag", "Taken designated English or French language test", "language.has_designated_test", source_url=source.ircc_source_url, source_section="Language / Designated test"),
        FieldDefinition("email_flag", "Use an email for application correspondence", "application.has_correspondence_email", source_url=source.ircc_source_url, source_section="Contact information / Question 6 (internal applicability)"),
        FieldDefinition("email", "Email for application correspondence (representative if appointed)", "application.correspondence_email", condition=Condition("application.has_correspondence_email", "equals", "yes"), source_url=source.ircc_source_url, source_section="Contact information / Question 6"),
        FieldDefinition("phone_flag", "Provide a primary telephone number", "application.has_primary_phone", source_url=source.ircc_source_url, source_section="Contact information / Question 3 (internal applicability)"),
        FieldDefinition("phone_region", "Primary telephone region", "application.primary_phone_region", condition=Condition("application.has_primary_phone", "equals", "yes"), source_url=source.ircc_source_url, source_section="Contact information / Question 3"),
        FieldDefinition("phone_type", "Primary telephone type", "application.primary_phone_type", condition=Condition("application.has_primary_phone", "equals", "yes"), source_url=source.ircc_source_url, source_section="Contact information / Question 3"),
        FieldDefinition("phone_number", "Primary telephone including country code (digits, optional leading +)", "application.primary_phone_number", condition=Condition("application.has_primary_phone", "equals", "yes"), source_url=source.ircc_source_url, source_section="Contact information / Question 3"),
    ))
    addresses = SectionDefinition("ircc_addresses", "Mailing and residential address evidence", (
        FieldDefinition("mail_kind", "Mailing address format", "application.mailing.kind", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_box", "Mailing post office box", "application.mailing.po_box", condition=Condition("application.mailing.kind", "equals", "po_box"), source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_no", "Mailing street number", "application.mailing.street_number", condition=Condition("application.mailing.kind", "equals", "street"), source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_street", "Mailing street name", "application.mailing.street_name", condition=Condition("application.mailing.kind", "equals", "street"), source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_unit", "Mailing apartment or unit (not_applicable if none)", "application.mailing.unit", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_city", "Mailing city or town", "application.mailing.city", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_country", "Mailing country or territory (Canada for IMM5709)", "application.mailing.country", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_region", "Mailing province or state (not_applicable if none)", "application.mailing.region", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("mail_postal", "Mailing postal or ZIP code (not_applicable if none)", "application.mailing.postal_code", source_url=source.ircc_source_url, source_section="Contact information / Question 1"),
        FieldDefinition("same_address", "Residential address is the same as mailing address", "application.residential_same_as_mailing", source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_no", "Residential street number", "application.residential.street_number", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_street", "Residential street name", "application.residential.street_name", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_unit", "Residential apartment or unit (not_applicable if none)", "application.residential.unit", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_city", "Residential city or town", "application.residential.city", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_country", "Residential country or territory", "application.residential.country", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_region", "Residential province or state (not_applicable if none)", "application.residential.region", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
        FieldDefinition("res_postal", "Residential postal or ZIP code (not_applicable if none)", "application.residential.postal_code", condition=Condition("application.residential_same_as_mailing", "equals", "no"), source_url=source.ircc_source_url, source_section="Contact information / Question 2"),
    ))
    health = SectionDefinition("ircc_health_declarations", "Health declarations (review only)", (
        FieldDefinition("tb_declaration", "Applicant or family pulmonary tuberculosis history, or close TB contact within the last two years", "background.tb_history_or_contact", source_url=source.ircc_source_url, source_section="Background information / Question 1a"),
        FieldDefinition("tb_details", "TB declaration details and affected family member name, if applicable", "background.tb_history_or_contact_details", condition=Condition("background.tb_history_or_contact", "equals", "yes"), source_url=source.ircc_source_url, source_section="Background information / Question 1c (internal separate follow-up)"),
        FieldDefinition("services_declaration", "Physical or mental condition requiring health or social services beyond medication during Canadian stay", "background.health_services_beyond_medication", source_url=source.ircc_source_url, source_section="Background information / Question 1b"),
        FieldDefinition("services_details", "Details of health or social services declaration", "background.health_services_beyond_medication_details", condition=Condition("background.health_services_beyond_medication", "equals", "yes"), source_url=source.ircc_source_url, source_section="Background information / Question 1c (internal separate follow-up)"),
    ))
    civil = SectionDefinition("ircc_civil_status", "Current marital and immigration status", (
        FieldDefinition("civil_status", "Current marital status", "identity.marital_status", source_url=source.ircc_source_url, source_section="Personal details / Question " + ("10" if source.code == "IMM1294" else "9")),
        FieldDefinition("partner_flag", "Current spouse or common-law details applicable (reviewed)", "identity.current_partner_details_applicable", source_url=source.ircc_source_url, source_section="Personal details / Question " + ("10" if source.code == "IMM1294" else "9") + " (internal applicability)"),
        FieldDefinition("partner_date", "Current marriage or common-law start date", "identity.current_partner_start_date", condition=Condition("identity.current_partner_details_applicable", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("10" if source.code == "IMM1294" else "9")),
        FieldDefinition("partner_family", "Current spouse or partner family name", "identity.current_partner_family_name", condition=Condition("identity.current_partner_details_applicable", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("10" if source.code == "IMM1294" else "9")),
        FieldDefinition("partner_given", "Current spouse or partner given names", "identity.current_partner_given_name", condition=Condition("identity.current_partner_details_applicable", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("10" if source.code == "IMM1294" else "9")),
        FieldDefinition("residence_country", "Current country or territory of residence", "immigration.current_country", source_url=source.ircc_source_url, source_section="Personal details / Question " + "7"),
        FieldDefinition("residence_status", "Current immigration status in country of residence", "immigration.current_status", source_url=source.ircc_source_url, source_section="Personal details / Question " + "7"),
        FieldDefinition("status_other", "Other status details", "immigration.current_status_other", condition=Condition("immigration.current_status", "equals", "other"), source_url=source.ircc_source_url, source_section="Personal details / Question " + "7"),
        FieldDefinition("dates_flag", "Current status or residence dates applicable (reviewed)", "immigration.current_status_dates_applicable", source_url=source.ircc_source_url, source_section="Personal details / Question " + "7" + " (internal applicability)"),
        FieldDefinition("status_from", "Current status or residence start date", "immigration.current_status_from", condition=Condition("immigration.current_status_dates_applicable", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + "7"),
        FieldDefinition("status_to", "Current status or residence end date", "immigration.current_status_to", condition=Condition("immigration.current_status_dates_applicable", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + "7"),
    ))
    former = SectionDefinition("ircc_former_relationship", "Former partner details (one reviewed record)", (
        FieldDefinition("former_family", "Former partner family name(s)", "history.previous_partner.family_name", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
        FieldDefinition("former_given", "Former partner given name(s)", "history.previous_partner.given_name", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
        FieldDefinition("former_dob", "Former partner date of birth", "history.previous_partner.date_of_birth", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
        FieldDefinition("former_type", "Former relationship type", "history.previous_partner.relationship_type", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
        FieldDefinition("former_start", "Former relationship start date", "history.previous_partner.start_date", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
        FieldDefinition("former_end", "Former relationship end date", "history.previous_partner.end_date", condition=Condition("history.has_previous_relationships", "equals", "yes"), source_url=source.ircc_source_url, source_section="Personal details / Question " + ("11" if source.code == "IMM1294" else "10")),
    ))
    entry = SectionDefinition("ircc_canadian_entry", "Coming into Canada", (
        FieldDefinition("first_date", "Date first entered Canada", "immigration.entry.first_date", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 1"),
        FieldDefinition("first_place", "Place first entered Canada", "immigration.entry.first_place", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 1"),
        FieldDefinition("purpose", "Original visit purpose", "immigration.entry.original_purpose", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 2"),
        FieldDefinition("purpose_other", "Other original visit purpose details", "immigration.entry.original_purpose_other", condition=Condition("immigration.entry.original_purpose", "equals", "other"), source_url=source.ircc_source_url, source_section="Coming into Canada / Question 2"),
        FieldDefinition("recent_date", "Most recent Canadian entry date", "immigration.entry.recent_date", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 3"),
        FieldDefinition("recent_place", "Most recent Canadian entry place", "immigration.entry.recent_place", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 3"),
        FieldDefinition("document", "Most recent visitor record, study or work permit document number", "immigration.entry.latest_document_number", source_url=source.ircc_source_url, source_section="Coming into Canada / Question 4"),
    ))
    return FormManifest(
        code=source.code, form_revision=source.revision_label,
        manifest_version="ircc-guidance-entry-relationship-subset-2026-11-30-v11",
        filing_context=source.filing_context,
        sections=(*observed.sections, guided, extra, finance, background, intended, prior, personal, addresses, health, civil, former, *((entry,) if source.code == "IMM5709" else ())))


MANIFESTS: dict[str, FormManifest] = {
    code: guided_subset_manifest(source) for code, source in REGISTRY.items()
}
