"""Internal address consistency checks; no postal service or eligibility validation."""
import re

PREFIXES = ("application.mailing.", "application.residential.")
OPTIONAL = {"unit", "region", "postal_code"}
REP_FIELDS = {"street_number":"street_no", "street_name":"street_name",
              "unit":"unit", "city":"city", "country":"country",
              "region":"province", "postal_code":"postal_code"}


def plausible_address_component(path, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 300:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    key = path.rsplit(".", 1)[-1]
    if value.casefold() in {"not_applicable", "n/a", "na"}:
        return key in OPTIONAL and value == "not_applicable"
    if key in {"po_box", "street_number"}:
        return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 /-]{0,39}", value))
    return True


def address_conflicts(values, filing_context=None):
    """Check only provided answers; missing active evidence is checked separately."""
    errors = []
    for prefix in PREFIXES:
        if prefix == PREFIXES[1] and values.get("application.residential_same_as_mailing") == "yes":
            continue
        components = {k.removeprefix(prefix): v for k,v in values.items()
                      if k.startswith(prefix)}
        for key, value in components.items():
            if key == "kind":
                continue
            if not plausible_address_component(prefix + key, value):
                errors.append(prefix + key + ":invalid")
        if components.get("country", "").casefold() == "canada":
            if components.get("region") == "not_applicable":
                errors.append(prefix + "region:canada_required")
            if "postal_code" in components and not re.fullmatch(
                    r"[A-Za-z][0-9][A-Za-z] ?[0-9][A-Za-z][0-9]",
                    components["postal_code"]):
                errors.append(prefix + "postal_code:canada_format")
    if (filing_context == "inside_canada" and "application.mailing.country" in values
            and values["application.mailing.country"].casefold() != "canada"):
        errors.append("application.mailing.country:inside_canada_review")
    if (values.get("application.mailing.kind") == "po_box"
            and values.get("application.residential_same_as_mailing") == "yes"):
        errors.append("po_box_cannot_establish_residential_address")
    return errors


def representative_mailing_matches(study_fields, rep_fields):
    study = {f["canonical_path"]: f["value"] for f in study_fields
             if f["status"] == "verified_source_value" and f["condition_state"] == "active"}
    rep = {f["key"]: f["value"] for f in rep_fields
           if f["status"] == "verified_source_value"}
    if study.get("application.mailing.kind") != "street":
        return False
    for key, rep_key in REP_FIELDS.items():
        a, b = study.get("application.mailing." + key), rep.get(rep_key)
        if not a or not b:
            return False
        if key == "postal_code":
            a, b = a.replace(" ", "").upper(), b.replace(" ", "").upper()
        if a != b:
            return False
    return True
