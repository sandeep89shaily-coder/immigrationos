"""Conservative review of entry chronology and one former-partner record.

No determination of relationship validity, lawful admission or permit eligibility.
"""
def entry_relationship_conflicts(values, filing_context=None):
    issues = []
    dob = values.get("identity.date_of_birth")
    first = values.get("immigration.entry.first_date")
    recent = values.get("immigration.entry.recent_date")
    former_dob = values.get("history.previous_partner.date_of_birth")
    start = values.get("history.previous_partner.start_date")
    end = values.get("history.previous_partner.end_date")
    current = values.get("identity.current_partner_start_date")
    if filing_context != "inside_canada" and any(
            k.startswith("immigration.entry.") for k in values):
        issues.append("inside_only_entry_evidence")
    if first and recent and first > recent:
        issues.append("entry_date_order")
    if dob and ((first and first < dob) or (recent and recent < dob)):
        issues.append("entry_before_birth")
    if first and recent and first == recent:
        first_place = values.get("immigration.entry.first_place")
        recent_place = values.get("immigration.entry.recent_place")
        if first_place and recent_place and first_place.strip().casefold() != recent_place.strip().casefold():
            # Same-day multiple crossings are possible. Require reconciliation
            # rather than silently selecting one place.
            issues.append("same_day_entry_place_review")
    if start and end and start > end:
        issues.append("former_relationship_date_order")
    if start and ((dob and start < dob) or (former_dob and start < former_dob)):
        issues.append("former_relationship_before_birth")
    if end and current and end > current:
        issues.append("relationship_period_overlap_review")
    return issues
