# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer Type without Partnership (setup/customer_type.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_customer_type
"""

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.setup import customer_type as ct


class TestCustomerType(TestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_partnership_is_not_offered(self):
		ct.execute()
		self.assertEqual(frappe.get_meta("Customer").get_options("customer_type"), "Company\nIndividual")
		self.assertIn("Partnership", frappe.get_meta("Supplier").get_options("supplier_type"))

	def test_existing_partnership_customers_become_company(self):
		doc = frappe.get_doc({"doctype": "Customer", "customer_name": "TEST-CT", "customer_type": "Partnership"})
		doc.name = "TEST-CT"
		doc.db_insert()
		ct.execute()
		self.assertEqual(frappe.db.get_value("Customer", "TEST-CT", "customer_type"), "Company")

	def test_incoming_partnership_is_saved_as_company(self):
		doc = frappe.new_doc("Customer")
		doc.customer_type = "Partnership"
		doc.run_method("before_validate")
		self.assertEqual(doc.customer_type, "Company")
