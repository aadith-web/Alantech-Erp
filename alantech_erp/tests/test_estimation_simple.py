# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Estimation: cost from the Item master, and the quotation's price against it (sales/quotation.py
check_estimation_price)."""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.alantech.doctype.estimation.estimation import item_cost, make_quotation
from alantech_erp.sales import PENDING_MANAGER
from alantech_erp.tests.test_quotation_approval import TestQuotationApproval as Base


class TestEstimationSimple(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		Base.prepare_data(cls)

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_messages()

	def _estimation(self):
		"""Cost 1000, contingencies 0, margin 20 %: price 1200."""
		doc = frappe.get_doc({
			"doctype": "Estimation", "customer": self.customer, "company": self.company, "currency": self.currency,
			"estimation_date": nowdate(), "quote_item": "TEST-QA-ITEM", "contingency_pct": 0, "profit_pct": 20,
			"items": [{"section": "RO", "cost_head": "Pump", "qty": 1, "unit_cost": 1000, "addon_pct": 0}],
		}).insert()
		doc.submit()
		self.assertEqual((doc.cost_price, doc.grand_selling_price), (1000, 1200))
		return doc

	def _quotation(self, estimation, rate):
		frappe.clear_messages()
		return frappe.get_doc({
			"doctype": "Quotation", "quotation_to": "Customer", "party_name": self.customer, "company": self.company,
			"currency": self.currency, "conversion_rate": 1, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			"alt_estimation": estimation.name, "alt_sales_manager": self.manager,
			"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": rate}],
		}).insert()

	def _titles(self):
		return [m.get("title") for m in frappe.get_message_log()]

	def test_quotation_made_from_it_has_no_warning(self):
		quotation = make_quotation(self._estimation().name)
		quotation.alt_sales_manager = self.manager
		frappe.clear_messages()
		quotation.insert()
		self.assertEqual(quotation.net_total, 1200)
		self.assertFalse({"Below Cost", "Below Estimation Price"} & set(self._titles()))

	def test_below_the_price_is_warned_and_can_go_on(self):
		doc = self._quotation(self._estimation(), 1100)
		self.assertIn("Below Estimation Price", self._titles())
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Submit for Approval")
		self.assertEqual(frappe.db.get_value("Quotation", doc.name, "workflow_state"), PENDING_MANAGER)

	def test_below_the_cost_is_saved_but_not_sent(self):
		doc = self._quotation(self._estimation(), 900)
		self.assertIn("Below Cost", self._titles())
		with self.assertRaises(frappe.ValidationError):
			apply_workflow(frappe.get_doc("Quotation", doc.name), "Submit for Approval")

	def test_item_cost(self):
		item = frappe.get_doc("Item", "TEST-QA-ITEM")
		item.db_set({"last_purchase_rate": 0, "valuation_rate": 0})
		frappe.clear_document_cache("Item", item.name)
		self.assertEqual(item_cost(item.name, self.currency, self.company)["unit_cost"], 0)
		item.db_set("valuation_rate", 80)
		frappe.clear_document_cache("Item", item.name)
		self.assertEqual(item_cost(item.name, self.currency, self.company)["unit_cost"], 80)
		item.db_set("last_purchase_rate", 95)
		frappe.clear_document_cache("Item", item.name)
		row = item_cost(item.name, self.currency, self.company)
		self.assertEqual((row["unit_cost"], row["uom"]), (95, item.stock_uom))
		self.assertTrue(row["cost_head"])

	def test_typed_rows_still_work(self):
		self.assertFalse(self._estimation().items[0].item_code)
