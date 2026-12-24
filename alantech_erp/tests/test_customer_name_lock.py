# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer name fixed from the first submitted Sales Invoice (sales/customer.py validate_name_lock)."""

import frappe
from frappe.tests import IntegrationTestCase

NAME = "TEST-NL Customer"


class TestCustomerNameLock(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("name_lock_test")
		self.addCleanup(frappe.db.rollback, save_point="name_lock_test")
		self.raw("Customer", NAME, customer_name=NAME, customer_type="Company")

	def raw(self, doctype, name, **values):
		doc = frappe.get_doc({"doctype": doctype, **values})
		doc.name = name
		doc.db_insert()

	def change(self, field="customer_name", value="TEST-NL Changed"):
		from alantech_erp.sales.customer import validate_name_lock

		doc = frappe.get_doc("Customer", NAME)
		doc.load_doc_before_save()
		doc.set(field, value)
		validate_name_lock(doc)

	def rename(self):
		frappe.get_doc("Customer", NAME).run_method("before_rename", NAME, "TEST-NL Changed", False)

	def test_up_to_the_sales_order(self):
		self.raw("Sales Order", "TEST-NL-SO", customer=NAME, docstatus=1)
		self.raw("Sales Invoice", "TEST-NL-SI-DRAFT", customer=NAME, docstatus=0)
		self.change()
		self.rename()

	def test_not_after_an_invoice(self):
		self.raw("Sales Invoice", "TEST-NL-SI", customer=NAME, docstatus=1)
		for field in ("customer_name", "alt_first_name", "alt_last_name"):
			with self.subTest(field=field):
				self.assertRaisesRegex(frappe.ValidationError, "invoice is generated", self.change, field)
		self.assertRaisesRegex(frappe.ValidationError, "invoice is generated", self.rename)
		self.change("website", "example.com")  # the other fields stay editable
