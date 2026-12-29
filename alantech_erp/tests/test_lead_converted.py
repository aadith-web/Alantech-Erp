# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""A Converted Lead is read only (sales/lead.py check_converted_is_read_only)."""

import frappe
from frappe.tests import IntegrationTestCase


class TestLeadConverted(IntegrationTestCase):
	def setUp(self):
		self.lead = frappe.get_doc({
			"doctype": "Lead", "first_name": "TEST-LC", "company_name": "TEST-LC", "enquiry_description": "RO plant",
			"email_id": "test-lc@example.com", "mobile_no": "+91-9847055124", "notes": [{"note": "RO plant"}],
		}).insert()

	def tearDown(self):
		frappe.db.rollback()

	def _convert(self):
		self.lead.db_set("status", "Converted")
		return frappe.get_doc("Lead", self.lead.name)

	def test_open_lead_can_be_changed(self):
		self.lead.website = "https://a.example.com"
		self.lead.save()

	def test_converted_lead_cannot_be_changed(self):
		for field, value in (("website", "https://b.example.com"), ("annual_revenue", 500), ("status", "Open"), ("city", "Kochi")):
			doc = self._convert()
			doc.set(field, value)
			with self.assertRaises(frappe.ValidationError, msg=field):
				doc.save()

	def test_note_can_still_be_added(self):
		self._convert().add_note("Called after conversion")
		self.assertEqual(len(frappe.get_doc("Lead", self.lead.name).notes), 2)

	def test_address_change_does_not_reach_it(self):
		address = frappe.get_doc({
			"doctype": "Address", "address_type": "Billing", "address_line1": "Old Road", "city": "Kochi", "state": "Kerala", "country": "India",
			"links": [{"link_doctype": "Lead", "link_name": self.lead.name}],
		}).insert()
		self._convert()
		address.city = "Thrissur"
		address.save()
		self.assertEqual(frappe.db.get_value("Lead", self.lead.name, "city"), "Kochi")
