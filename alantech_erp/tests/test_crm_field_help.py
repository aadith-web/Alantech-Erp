# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import crm_field_help as help_text


class TestCRMFieldHelp(IntegrationTestCase):
	def test_every_field_has_a_text(self):
		for doctype, texts in help_text.HELP.items():
			meta = frappe.get_meta(doctype)
			for fieldname, text in texts.items():
				self.assertLessEqual(len(text), 150, fieldname)
				if meta.get_field(fieldname):
					self.assertTrue(meta.get_field(fieldname).description, f"{doctype}.{fieldname}")

	def test_own_texts_are_kept(self):
		make_property_setter("Lead", "job_title", "description", "Own text", "Small Text", validate_fields_for_doctype=False)
		make_property_setter("Lead", "phone", "description", "", "Small Text", validate_fields_for_doctype=False)
		frappe.db.set_default(help_text.FLAG, "0")  # as a later version
		help_text.execute()
		meta = frappe.get_meta("Lead")
		self.assertEqual(meta.get_field("job_title").description, "Own text")
		self.assertFalse(meta.get_field("phone").description)

	def test_icons(self):
		for doctype, fieldname, icon in (
			("Lead", "status", 1), ("Lead", "mobile_no", 0), ("Opportunity", "alt_forecast_category", 1),
			("Quotation", "conversion_rate", 0), ("Quotation Item", "rate", 0),
		):
			self.assertEqual(frappe.utils.cint(frappe.get_meta(doctype).get_field(fieldname).get(help_text.ICON)), icon, fieldname)
