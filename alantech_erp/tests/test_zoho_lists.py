# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead Source and Industry as in Zoho (patches/v16/zoho_source_industry_lists.py); Industry of the Lead on its
Customer (sales/customer.py industry_from_lead)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.patches.v16 import zoho_source_industry_lists as lists
from alantech_erp.sales.customer import before_validate, make_customer_from_lead

INDUSTRY = "Packaging industry"


class TestZohoLists(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("zoho_lists")
		self.addCleanup(frappe.db.rollback, save_point="zoho_lists")

	def lead(self, **values):
		doc = frappe.new_doc("Lead")
		doc.update({"first_name": "TEST-ZL", "company_name": "TEST-ZL Foods", **values})
		doc.flags.ignore_mandatory = True
		return doc.insert().name

	def test_lists(self):
		for name in ("Airline", "Banking", "Other", "TEST-ZL Own"):
			if not frappe.db.exists("Industry Type", name):
				frappe.get_doc({"doctype": "Industry Type", "industry": name}).insert()
		lead = self.lead(industry="Banking")
		imported = self.lead(company_name="TEST-ZL Two", industry="Other")
		lists.execute()
		lists.execute()
		for doctype, _key, names, _file in lists.LISTS:
			self.assertFalse(set(names) - set(frappe.get_all(doctype, pluck="name")))
		self.assertFalse(frappe.db.exists("Industry Type", "Airline"))  # standard, not used
		self.assertTrue(frappe.db.exists("Industry Type", "TEST-ZL Own"))  # added by somebody
		self.assertEqual(frappe.db.get_value("Lead", lead, "industry"), "Banking")  # in use: kept
		self.assertTrue(frappe.db.exists("Industry Type", "Banking"))
		self.assertEqual(frappe.db.get_value("Lead", imported, "industry"), "Others")

	def test_industry_of_the_lead(self):
		lists.execute()
		lead = self.lead(industry=INDUSTRY)
		self.assertEqual(make_customer_from_lead(lead).industry, INDUSTRY)
		for chosen, customer_type, expected in (
			(None, "Company", INDUSTRY), ("OEM", "Company", "OEM"), (None, "Individual", None),
		):
			customer = frappe.new_doc("Customer")
			customer.update({"customer_name": "TEST-ZL Foods", "lead_name": lead, "industry": chosen, "customer_type": customer_type})
			before_validate(customer)
			self.assertEqual(customer.industry, expected)
		self.assertFalse(make_customer_from_lead(self.lead(company_name="TEST-ZL Three")).industry)
