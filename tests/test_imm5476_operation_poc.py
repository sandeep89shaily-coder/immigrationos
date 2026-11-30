"""Five-operation fixture regressions: no PDF, signature or real-data exports."""
import xml.etree.ElementTree as ET
import pytest

from app import imm5476_operation_poc as ops
from app import imm5476_paid_cicc_poc as paid
from tests.test_imm5476_paid_cicc_poc import _blank_dataset


def fixture():
    root = _blank_dataset()
    page = paid.node(root, paid.BASE)
    for name in ("sectionC", "sectionD"):
        section = ET.SubElement(page, name)
        surname = ET.SubElement(section, "familyName")
        body = ET.SubElement(surname, "{http://www.w3.org/1999/xhtml}body")
        ET.SubElement(body, "{http://www.w3.org/1999/xhtml}p").text = "\u00a0"
        ET.SubElement(section, "givenName")
        ET.SubElement(section, "organization")
        if name == "sectionD":
            ET.SubElement(section, "signatrureApplicant")
            ET.SubElement(section, "dateApplicantSigned")
    return root


@pytest.mark.parametrize("operation,text_count,radio_count,export", [
    ("appoint", 21, 2, "1"), ("update_contact", 21, 2, "2"),
    ("cancel", 10, 1, "3"), ("replace", 24, 2, "4"),
    ("withdraw", 10, 1, "5"),
])
def test_five_operations_preserve_inactive_sections(operation, text_count, radio_count, export):
    root = fixture()
    text, radios = ops.populate_operation_dataset(root, operation)
    assert len(text) == text_count
    assert len(radios) == radio_count
    assert paid.node(root, paid.RADIO_PATHS["appoint"]).text == export
    for path, expected in {**text, **radios}.items():
        assert paid.node(root, path).text == expected
    for path in (ops.SECTION_C, ops.SECTION_D):
        active = ((path == ops.SECTION_C and operation in {"cancel", "replace"})
                  or (path == ops.SECTION_D and operation == "withdraw"))
        assert bool("".join(paid.node(root, path).itertext()).strip()) == active
    if operation in {"cancel", "withdraw"}:
        assert not (paid.node(root, paid.RADIO_PATHS["paid_cicc"]).text or "").strip()
    assert all(not "".join(e.itertext()).strip() for e in root.iter()
               if paid._local(e.tag) in paid.PROTECTED_FIELDS)


def test_rejects_unknown_operation_nonblank_signature_and_nonblank_surname():
    with pytest.raises(ValueError, match="Unsupported"):
        ops.operation_fixture("unknown")
    root = fixture()
    signed = paid.node(root, ops.SECTION_D + (("signatrureApplicant", 0),))
    signed.text = "Not blank"
    with pytest.raises(ValueError, match="Signature"):
        ops.populate_operation_dataset(root, "withdraw")
    root = fixture()
    surname = paid.node(root, ops.SECTION_C + (("familyName", 0),))
    surname[0][0].text = "Not blank"
    with pytest.raises(ValueError, match="Nonblank"):
        ops.populate_operation_dataset(root, "cancel")


def test_refuses_unpinned_pdf():
    with pytest.raises(ValueError, match="Unapproved"):
        ops.generate_fictional_operation_xdp(b"not approved", "replace")
