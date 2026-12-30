# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead > Create > Customer: an Individual gets the Lead's names (sales/customer.py name_from_lead)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.customer import make_customer_from_lead


class TestCustomerNameFromLead(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def _customer(self, **values):
		lead = frappe.get_doc({
			"doctype": "Lead", "enquiry_description": "RO plant", "email_id": "test-cn@example.com",
			"mobile_no": "+91-9847055661", "notes": [{"note": "RO plant"}], **values,
		}).insert()
		return make_customer_from_lead(lead.name)

	def test_individual(self):
		doc = self._customer(first_name="Aadith", last_name="Menon")
		self.assertEqual(
			(doc.customer_type, doc.alt_first_name, doc.alt_last_name, doc.customer_name),
			("Individual", "Aadith", "Menon", "Aadith Menon"),
		)

	def test_first_name_only_and_middle_name(self):
		doc = self._customer(first_name="Aadith")
		self.assertEqual((doc.alt_first_name, doc.alt_last_name or None, doc.customer_name), ("Aadith", None, "Aadith"))
		doc = self._customer(first_name="Aadith", middle_name="K", email_id="test-cn2@example.com", mobile_no="+91-9847055662")
		self.assertEqual(doc.alt_first_name, "Aadith K")

	def test_company_is_unchanged(self):
		doc = self._customer(first_name="Aadith", company_name="TEST-CN Co")
		self.assertEqual((doc.customer_type, doc.customer_name, doc.alt_first_name or None), ("Company", "TEST-CN Co", None))

	def test_territory(self):
		from alantech_erp.sales.customer import territory_from_lead

		territory = frappe.get_all("Territory", {"is_group": 0}, pluck="name", limit=1)[0]
		made = self._customer(first_name="Aadith", territory=territory)
		self.assertEqual(made.territory, territory)
		# the Lead picked on a new customer
		for before, after in ((None, territory), ("All Territories", territory), ("Chosen", "Chosen")):
			doc = frappe.new_doc("Customer")
			doc.update({"lead_name": made.lead_name, "territory": before})
			territory_from_lead(doc)
			self.assertEqual(doc.territory, after)
