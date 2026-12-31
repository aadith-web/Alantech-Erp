# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Discount per item row (setup/item_discount.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_item_discount
"""

import frappe
from frappe.utils import add_days, nowdate

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.setup.item_discount import ITEM_TABLES, LABEL, amount_column, execute


class TestItemDiscount(TestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_discount_is_a_column_and_always_available(self):
		execute()
		amount_column()
		for doctype in ITEM_TABLES:
			meta = frappe.get_meta(doctype)
			names = [df.fieldname for df in meta.fields]
			amount = meta.get_field("discount_amount")
			self.assertEqual((amount.in_list_view, amount.hidden, amount.label), (1, 0, LABEL), doctype)
			self.assertFalse(meta.get_field("discount_percentage").in_list_view, doctype)
			self.assertEqual(names.index("discount_amount"), names.index("discount_percentage") + 1, doctype)
			for field in ("discount_percentage", "discount_amount"):
				self.assertFalse(meta.get_field(field).depends_on, f"{doctype} {field}")

	def test_a_change_made_on_the_site_is_kept(self):
		execute()
		setter = {"doc_type": "Sales Order Item", "field_name": "discount_amount", "property": "in_list_view"}
		amount_column()
		frappe.db.set_value("Property Setter", setter, "value", "0")
		execute()
		amount_column()
		self.assertEqual(frappe.db.get_value("Property Setter", setter, "value"), "0")

	def test_each_row_has_its_own_discount(self):
		"""The totals of an order with a percentage, an amount and no discount."""
		order = frappe.new_doc("Sales Order")
		order.update({"company": frappe.get_all("Company", pluck="name")[0], "currency": "INR", "conversion_rate": 1,
			"transaction_date": nowdate(), "delivery_date": add_days(nowdate(), 5)})
		for values in ({"discount_percentage": 10}, {"discount_amount": 100}, {}):
			order.append("items", {"item_code": "x", "qty": 2, "price_list_rate": 500, **values})
		order.calculate_taxes_and_totals()
		self.assertEqual([r.rate for r in order.items], [450, 400, 500])
		self.assertEqual(order.net_total, 2700)
