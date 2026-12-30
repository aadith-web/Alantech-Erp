# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The client's LPO on the Sales Order: on the Details tab, needed to submit; no "Order For"."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.sales_order import before_submit
from alantech_erp.setup import sales_order_form


class TestSalesOrderLPO(IntegrationTestCase):
	def test_fields_follow_delivery_date(self):
		sales_order_form.execute()
		order = [f.fieldname for f in frappe.get_meta("Sales Order").fields]
		at = order.index("delivery_date")
		self.assertEqual(order[at + 1 : at + 4], list(sales_order_form.LPO_FIELDS))
		self.assertEqual(len(order), len(set(order)))
		self.assertFalse(frappe.get_meta("Sales Order").has_field("alt_order_category"))

	def test_lpo_is_needed_to_submit(self):
		so = frappe.new_doc("Sales Order")
		with self.assertRaises(frappe.ValidationError) as error:
			before_submit(so)
		self.assertIn("LPO Attachment", str(error.exception))
		self.assertNotIn("Order For", str(error.exception))


class TestLpoMandatoryInForm(IntegrationTestCase):
	def test_draft_asks_for_all_three(self):
		from alantech_erp.setup.sales_order_form import LPO_FIELDS, MANDATORY

		meta = frappe.get_meta("Sales Order")
		for field in LPO_FIELDS:
			self.assertEqual(meta.get_field(field).mandatory_depends_on, MANDATORY)
			self.assertFalse(meta.get_field(field).hidden)
