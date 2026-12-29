# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.contact_address_reference import SECTIONS, execute


class TestContactAddressReference(IntegrationTestCase):
	def test_reference_section_is_hidden(self):
		execute()
		for doctype, section in SECTIONS.items():
			self.assertEqual(frappe.get_meta(doctype).get_field(section).hidden, 1)

	def test_primary_contact_is_outside_the_section(self):
		execute()
		section = None
		for df in frappe.get_meta("Contact").fields:
			if df.fieldtype == "Section Break":
				section = df.fieldname
			if df.fieldname == "is_primary_contact":
				self.assertEqual(section, "contact_section")

	def test_more_information_fields_follow_company_name(self):
		execute()
		meta = frappe.get_meta("Contact")
		for fieldname in ("more_info", "user", "status", "address"):
			self.assertEqual(meta.get_field(fieldname).hidden, 1)
		order = [df.fieldname for df in meta.fields]
		at = order.index("company_name")
		self.assertIn("department", order[at + 1 : at + 5])

	def test_disabled_is_not_shown_on_a_new_record(self):
		execute()
		for doctype, fieldname in (("Address", "disabled"), ("Contact", "unsubscribed")):
			self.assertEqual(frappe.get_meta(doctype).get_field(fieldname).depends_on, "eval:!doc.__islocal")
