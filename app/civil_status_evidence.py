"""Reviewed internal civil/status consistency; no legal status determination."""
STATUS_CHOICES = {
    "identity.marital_status": {"annulled", "common_law", "divorced", "married",
                                "separated", "single", "widowed"},
    "immigration.current_status": {"citizen", "permanent_resident", "visitor", "worker",
                                   "student", "other", "protected_person", "refugee_claimant"},
}
RESTORATION_TEXT = "Out of status, restoration"


def civil_status_conflicts(values, filing_context=None):
    errors = []
    marital = values.get("identity.marital_status")
    partner = values.get("identity.current_partner_details_applicable")
    if marital in {"married", "common_law"} and partner == "no":
        errors.append("current_partner_required")
    if marital in {"single", "divorced", "widowed", "annulled"} and partner == "yes":
        errors.append("current_partner_applicability_conflict")
    if marital == "single" and values.get("history.has_previous_relationships") == "yes":
        errors.append("single_previous_relationship_conflict")
    if marital in {"divorced", "widowed", "annulled"} and values.get("history.has_previous_relationships") == "no":
        errors.append("previous_relationship_declaration_conflict")
    dob = values.get("identity.date_of_birth")
    start = values.get("identity.current_partner_start_date")
    if dob and start and start < dob:
        errors.append("partner_start_before_birth")
    status = values.get("immigration.current_status")
    dates = values.get("immigration.current_status_dates_applicable")
    other = values.get("immigration.current_status_other")
    if filing_context == "inside_canada":
        if values.get("immigration.current_country") not in {None, "Canada"}:
            errors.append("inside_canada_residence_conflict")
        if status in {"citizen", "permanent_resident"}:
            errors.append("inside_canada_status_outside_subset")
    restoration = status == "other" and other == RESTORATION_TEXT
    if restoration:
        if filing_context == "outside_canada":
            errors.append("restoration_outside_canada_conflict")
        if dates == "yes":
            errors.append("restoration_status_dates_must_be_blank")
    elif status and status != "unsure" and dates == "no":
        errors.append("current_status_dates_required")
    begin = values.get("immigration.current_status_from")
    end = values.get("immigration.current_status_to")
    if begin and end and end < begin:
        errors.append("current_status_date_order")
    return errors
