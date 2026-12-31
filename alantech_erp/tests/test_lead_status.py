# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead status: Lead, Not Qualified and Inactive cannot be picked (sales/lead.py NOT_SELECTABLE)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.lead import NOT_SELECTABLE


class TestLeadStatus(IntegrationTestCase):
	def lead(self, **values):
		doc = frappe.get_doc(
			{
				"doctype": "Lead", "first_name": "TEST-LST", "email_id": f"{frappe.generate_hash(length=8)}@example.com",
				**values,
			}
		)
		doc.flags.ignore_mandatory = True
		doc.flags.ignore_links = True
		return doc

	def insert(self, **values):
		doc = self.lead(**values)
		return doc.insert()

	def test_new_lead_is_open(self):
		self.assertEqual(self.insert().status, "Open")
		self.assertEqual(self.insert(status="Lead").status, "Open")

	def test_cannot_be_created_with_them(self):
		for status in ("Inactive", "Not Qualified"):
			self.assertRaises(frappe.ValidationError, self.insert, status=status)

	def test_cannot_be_changed_to_them(self):
		doc = self.insert()
		for status in NOT_SELECTABLE:
			doc.reload()
			doc.status = status
			doc.flags.ignore_mandatory = True
			self.assertRaises(frappe.ValidationError, doc.save)

	def test_lead_that_has_one_can_be_saved_and_changed(self):
		doc = self.insert()
		for status in NOT_SELECTABLE:
			frappe.db.set_value("Lead", doc.name, "status", status)  # as the daily check does
			doc.reload()
			doc.job_title = f"TEST {status}"
			doc.flags.ignore_mandatory = True
			doc.save()
			self.assertEqual(doc.status, status)
			doc.status = "Interested"
			doc.save()
			self.assertEqual(doc.status, "Interested")
