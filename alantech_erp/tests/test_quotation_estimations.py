# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Estimation number and amount on the Quotation (sales/quotation.py get_estimations)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.quotation import get_estimations

CUSTOMER, OTHER, USER = "TEST-QE Customer", "TEST-QE Other", "test-qe@example.com"


class TestQuotationEstimations(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("quotation_estimations")
		self.addCleanup(frappe.db.rollback, save_point="quotation_estimations")
		self.addCleanup(frappe.set_user, "Administrator")

	def estimation(self, name, customer=CUSTOMER, docstatus=1, amount=1000, date="2026-12-01"):
		doc = frappe.get_doc(
			{"doctype": "Estimation", "customer": customer, "docstatus": docstatus, "grand_selling_price": amount,
			"estimation_date": date, "currency": "INR"}
		)
		doc.name = name
		doc.db_insert()

	def test_of_the_customer(self):
		self.estimation("TEST-QE-1", amount=1200000)
		self.estimation("TEST-QE-2", docstatus=0, amount=500, date="2026-12-05")
		self.estimation("TEST-QE-3", docstatus=2)
		self.estimation("TEST-QE-4", customer=OTHER)
		answer = get_estimations(customer=CUSTOMER)
		self.assertEqual([(r.name, r.grand_selling_price) for r in answer["rows"]], [("TEST-QE-2", 500), ("TEST-QE-1", 1200000)])
		self.assertFalse({"cost_price", "profit_amount"} & set(answer["rows"][0]))

	def test_the_linked_one_only(self):
		self.estimation("TEST-QE-1")
		self.estimation("TEST-QE-2")
		answer = get_estimations(customer=CUSTOMER, estimation="TEST-QE-1")
		self.assertEqual([r.name for r in answer["rows"]], ["TEST-QE-1"])

	def test_quotation_to_the_lead(self):
		lead = "TEST-QE-LEAD"
		doc = frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER, "lead_name": lead, "customer_type": "Company"})
		doc.name = CUSTOMER
		doc.db_insert()
		self.estimation("TEST-QE-1")
		self.estimation("TEST-QE-2", customer=OTHER)
		self.assertEqual([r.name for r in get_estimations(lead=lead)["rows"]], ["TEST-QE-1"])
		self.assertEqual(get_estimations(lead="TEST-QE-NONE")["rows"], [])
		self.assertEqual(get_estimations()["rows"], [])

	def test_limit(self):
		for i in range(7):
			self.estimation(f"TEST-QE-{i}")
		answer = get_estimations(customer=CUSTOMER)
		self.assertEqual((len(answer["rows"]), answer["more"]), (5, 2))

	def test_not_without_access(self):
		self.estimation("TEST-QE-1")
		user = frappe.get_doc({"doctype": "User", "email": USER, "first_name": "QE", "send_welcome_email": 0})
		user.insert(ignore_permissions=True)
		frappe.set_user(USER)
		self.assertEqual(get_estimations(customer=CUSTOMER)["rows"], [])
