# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales Order: Order Type list (sales/order_type.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_order_type
"""

import frappe
from frappe.utils import add_days, nowdate

from alantech_erp.sales import order_type as ot
from alantech_erp.tests import test_quotation_approval as base

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestOrderType(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestQuotationApproval.prepare_data(cls)

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _order(self, order_type, delivery=10, **item):
		order = frappe.new_doc("Sales Order")
		order.update({"customer": self.customer, "company": self.company, "currency": self.currency, "conversion_rate": 1,
			"transaction_date": nowdate(), "delivery_date": add_days(nowdate(), delivery) if delivery else None,
			"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": 100, **item}]})
		order.order_type = order_type
		return order

	def test_list(self):
		df = frappe.get_meta("Sales Order").get_field("order_type")
		self.assertEqual(tuple(df.options.split("\n")), ("", *ot.ORDER_TYPES))
		self.assertFalse(df.default)
		self.assertTrue(df.reqd)

	def test_every_type_saves_and_the_old_one_does_not(self):
		for order_type in ot.ORDER_TYPES:
			order = self._order(order_type).insert(ignore_permissions=True)
			self.assertEqual(order.reload().order_type, order_type)
			self.assertTrue(order.items[0].delivery_date)
		self.assertRaises(frappe.ValidationError, self._order("Sales").insert)

	def test_delivery_date_stays_mandatory(self):
		self.assertRaises(frappe.ValidationError, self._order("Export Sales Order", delivery=None).insert)

	def test_from_a_quotation(self):
		from erpnext.selling.doctype.quotation.quotation import make_sales_order

		quotation = frappe.get_doc({"doctype": "Quotation", "quotation_to": "Customer", "party_name": self.customer,
			"company": self.company, "currency": self.currency, "conversion_rate": 1, "transaction_date": nowdate(),
			"valid_till": add_days(nowdate(), 30), "items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": 100}]})
		quotation.insert(ignore_permissions=True)
		frappe.db.set_value("Quotation", quotation.name, {"docstatus": 1, "workflow_state": "Client Approved", "status": "Open"})
		frappe.db.set_value("Quotation Item", {"parent": quotation.name}, "docstatus", 1)
		order = make_sales_order(quotation.name)
		self.assertFalse(order.order_type)
		order.order_type = "Trading Sales Order"
		order.delivery_date = add_days(nowdate(), 5)
		frappe.clear_messages()
		order.insert(ignore_permissions=True)
		self.assertNotIn("not of type", frappe.as_json(frappe.local.message_log))

	def test_submitted_order_with_the_old_type_can_be_updated(self):
		order = self._order("Export Sales Order").insert(ignore_permissions=True)
		frappe.db.set_value("Sales Order", order.name, {"docstatus": 1, "status": "To Deliver and Bill", "order_type": "Sales"})
		frappe.db.set_value("Sales Order Item", {"parent": order.name}, "docstatus", 1)
		order = frappe.get_doc("Sales Order", order.name)
		order.save(ignore_permissions=True)
		self.assertEqual(order.order_type, "Sales")
