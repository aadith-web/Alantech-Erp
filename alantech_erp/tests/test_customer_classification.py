# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer classification from the Lead's Country (sales/customer.py classify_from_lead)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales import TAX_LOCAL, TAX_OVERSEAS, TAX_TYPE_FIELD
from alantech_erp.sales.customer import before_validate, make_customer_from_lead


class TestCustomerClassification(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("classification_test")
		self.addCleanup(frappe.db.rollback, save_point="classification_test")

	def lead(self, country):
		doc = frappe.new_doc("Lead")
		doc.update({"first_name": "TEST-CC", "company_name": "TEST-CC Foods"})
		doc.flags.ignore_mandatory = True
		doc.insert()
		frappe.db.set_value("Lead", doc.name, "country", country)
		return doc.name

	def test_from_the_lead(self):
		for country, expected in (("United Arab Emirates", TAX_OVERSEAS), ("India", TAX_LOCAL), (None, TAX_LOCAL)):
			with self.subTest(country=country):
				customer = make_customer_from_lead(self.lead(country))
				self.assertEqual(customer.get(TAX_TYPE_FIELD), expected)
				self.assertEqual(customer.customer_name, "TEST-CC Foods")

	def test_on_save_and_the_choice_of_the_user(self):
		lead = self.lead("United Arab Emirates")
		for chosen, expected in ((None, TAX_OVERSEAS), (TAX_LOCAL, TAX_LOCAL)):
			with self.subTest(chosen=chosen):
				customer = frappe.new_doc("Customer")
				customer.update({"customer_name": "TEST-CC Foods", "lead_name": lead, TAX_TYPE_FIELD: chosen})
				before_validate(customer)
				self.assertEqual(customer.get(TAX_TYPE_FIELD), expected)
