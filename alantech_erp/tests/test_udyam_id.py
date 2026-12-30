import frappe
from frappe.tests import IntegrationTestCase

DEPENDS_ON = {
    "Customer": "eval:doc.alt_tax_type=='Local'",
    "Supplier": "eval:doc.gst_category!='Overseas'",
}
UDYAM_ID = "UDYAM-KL-00-0000000"


class TestUdyamID(IntegrationTestCase):
    def test_field_setup(self):
        for doctype, depends_on in DEPENDS_ON.items():
            field = frappe.get_meta(doctype).get_field("alt_udyam_id")
            self.assertIsNotNone(field, doctype)
            self.assertEqual(field.fieldtype, "Data")
            self.assertFalse(field.reqd)
            self.assertEqual(field.depends_on, depends_on)

    def test_value_saves_and_can_be_blank(self):
        for doctype in DEPENDS_ON:
            doc = frappe.new_doc(doctype)
            doc.set(f"{doctype.lower()}_name", f"Udyam Test {frappe.generate_hash(length=8)}")
            doc.alt_udyam_id = UDYAM_ID
            # this tests storage only, not the other Customer and Supplier rules
            doc.flags.ignore_validate = True
            doc.flags.ignore_mandatory = True
            doc.insert(ignore_permissions=True)
            self.assertEqual(frappe.db.get_value(doctype, doc.name, "alt_udyam_id"), UDYAM_ID)

            doc.reload()
            doc.alt_udyam_id = ""
            doc.flags.ignore_validate = True
            doc.flags.ignore_mandatory = True
            doc.save(ignore_permissions=True)
            self.assertFalse(frappe.db.get_value(doctype, doc.name, "alt_udyam_id"))

    def test_list_column_and_filter(self):
        for doctype in DEPENDS_ON:
            field = frappe.get_meta(doctype).get_field("alt_udyam_id")
            self.assertTrue(field.in_list_view, doctype)
            self.assertTrue(field.in_standard_filter, doctype)

            names = []
            for value in (UDYAM_ID, ""):
                doc = frappe.new_doc(doctype)
                doc.set(f"{doctype.lower()}_name", f"Udyam Test {frappe.generate_hash(length=8)}")
                doc.alt_udyam_id = value
                doc.flags.ignore_validate = True
                doc.flags.ignore_mandatory = True
                doc.insert(ignore_permissions=True)
                names.append(doc.name)

            found = frappe.get_all(
                doctype,
                filters=[["name", "in", names], ["alt_udyam_id", "is", "set"]],
                pluck="name",
            )
            self.assertEqual(found, [names[0]])
