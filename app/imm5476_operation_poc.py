"""Historical pinned IMM5476 five-operation data-only experiment.

Fixed fictional fixtures exclusively. No PDF editing, client data, legal
completeness, Adobe validation, signatures or submission. The selector
exports and C/D field names were inspected on the authentic 11-2025 blank.
"""
from hashlib import sha256
from io import BytesIO
import xml.etree.ElementTree as ET

from pypdf import PdfReader

from app.imm5476_official_poc import SOURCE_SHA256, _find_xfa_packet, _parse_xml
from app.imm5476_paid_cicc_poc import (
    BASE, TEXT_PATHS, FICTIONAL_VALUES, RADIO_PATHS, UNPAID,
    PROTECTED_FIELDS, node, full_pdf_name, _local, _XDP, _XFA,
)

OPERATION_EXPORTS = {
    "appoint": "1", "update_contact": "2", "cancel": "3",
    "replace": "4", "withdraw": "5",
}
APPLICANT_KEYS = tuple(list(TEXT_PATHS)[:7])
REPRESENTATIVE_KEYS = tuple(list(TEXT_PATHS)[7:])
SECTION_C = BASE + (("sectionC", 0),)
SECTION_D = BASE + (("sectionD", 0),)
OLD_REPRESENTATIVE = {
    "familyName": "Example", "givenName": "Ravi",
    "organization": "Fictional Previous Representative",
}


def operation_fixture(operation):
    """Return exactly the active observed fields, excluding all declarations."""
    if operation not in OPERATION_EXPORTS:
        raise ValueError("Unsupported fictional operation")
    keys = APPLICANT_KEYS
    if operation in {"appoint", "update_contact", "replace"}:
        keys += REPRESENTATIVE_KEYS
    text = {TEXT_PATHS[k]: FICTIONAL_VALUES[k] for k in keys}
    if operation in {"cancel", "replace", "withdraw"}:
        section = SECTION_D if operation == "withdraw" else SECTION_C
        text.update({section + ((name, 0),): value
                     for name, value in OLD_REPRESENTATIVE.items()})
    radios = {RADIO_PATHS["appoint"]: OPERATION_EXPORTS[operation]}
    if operation in {"appoint", "update_contact", "replace"}:
        radios[RADIO_PATHS["paid_cicc"]] = "1"
    return text, radios


def populate_operation_dataset(dataset, operation):
    text, radios = operation_fixture(operation)
    before = ET.fromstring(ET.tostring(dataset))
    allowed = set(text) | set(radios)
    for path, value in text.items():
        target = node(dataset, path)
        if (target.text or "").strip():
            raise ValueError("Source text is not blank")
        if path[-1][0] == "familyName":
            if len(target) != 1 or _local(target[0].tag) != "body":
                raise ValueError("Unexpected surname structure")
            if "".join(target.itertext()).strip():
                raise ValueError("Nonblank rich-text surname")
            target.remove(target[0])
        elif len(target):
            raise ValueError("Unexpected text children")
        target.text = value
    for path, value in radios.items():
        target = node(dataset, path)
        if len(target) or (target.text or "").strip():
            raise ValueError("Source radio is not blank")
        target.text = value
    if (node(dataset, UNPAID).text or "").strip():
        raise ValueError("Unexpected unpaid selection")
    for entry in dataset.iter():
        if _local(entry.tag) in PROTECTED_FIELDS and "".join(entry.itertext()).strip():
            raise ValueError("Signature or declaration date must remain blank")
    # Restore just the changed nodes on a copy. Exact structural equality
    # then proves that no inactive field or other node was modified.
    restored = ET.fromstring(ET.tostring(dataset))
    for path in allowed:
        old, new = node(before, path), node(restored, path)
        new.clear()
        new.attrib.update(old.attrib)
        new.text, new.tail = old.text, old.tail
        for child in old:
            new.append(ET.fromstring(ET.tostring(child)))
    if ET.tostring(restored) != ET.tostring(before):
        raise ValueError("Unexpected mutation outside active controls")
    return text, radios


def generate_fictional_operation_xdp(raw, operation):
    if len(raw) > 12 * 1024 * 1024 or sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Unapproved historical template revision")
    reader = PdfReader(BytesIO(raw), strict=True)
    if len(reader.pages) != 4 or "/UR3" not in reader.trailer["/Root"]["/Perms"].get_object():
        raise ValueError("Historical PDF baseline changed")
    fields = reader.get_fields() or {}
    text, radios = operation_fixture(operation)
    for path in text:
        field = fields.get(full_pdf_name(path))
        if field is None or str(field.get("/FT")) != "/Tx" or field.get("/V") not in (None, ""):
            raise ValueError("Unexpected PDF text binding")
    for path, export in radios.items():
        field = fields.get(full_pdf_name(path))
        if field is None or str(field.get("/FT")) != "/Btn":
            raise ValueError("Unexpected PDF radio binding")
        if "/" + str(int(export) - 1) not in field.get("/_States_", []):
            raise ValueError("Expected AcroForm radio state absent")
    dataset = _parse_xml(_find_xfa_packet(reader, "datasets").get_object().get_data())
    text, radios = populate_operation_dataset(dataset, operation)
    xml = (b'<?xml version="1.0" encoding="UTF-8"?>\n'
           b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">'
           + ET.tostring(dataset, encoding="utf-8") + b'</xdp:xdp>')
    root = _parse_xml(xml)
    if root.tag != f"{{{_XDP}}}xdp" or len(root) != 1 or root[0].tag != f"{{{_XFA}}}datasets":
        raise ValueError("Unexpected XDP structure")
    for path, expected in {**text, **radios}.items():
        if node(root[0], path).text != expected:
            raise ValueError("Active control failed XDP roundtrip")
    return xml
