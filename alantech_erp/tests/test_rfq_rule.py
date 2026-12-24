"""Unit tests for purchase/rfq_rule.py. The database is faked, so no records are created."""

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from alantech_erp.purchase import rfq_rule


class Blocked(Exception):
	pass


class FakePO(NS):
	def get(self, key):
		return getattr(self, key, None)

	def get_doc_before_save(self):
		return self.before


class TestRFQRule(unittest.TestCase):
	def setUp(self):
		self.enabled = 1
		self.items = {
			"STOCK": NS(is_stock_item=1, alt_rfq_exempt=0),
			"SERVICE": NS(is_stock_item=0, alt_rfq_exempt=0),
			"EXEMPT": NS(is_stock_item=1, alt_rfq_exempt=1),
		}
		self.records = {
			("Supplier Quotation Item", "SQI-1"): NS(parent="SQ-1", item_code="STOCK", request_for_quotation="RFQ-1"),
			("Supplier Quotation", "SQ-1"): NS(docstatus=1, supplier="SUP-1"),
			("Request for Quotation", "RFQ-1"): 1,
		}
		fake = patch.object(rfq_rule, "frappe").start()
		patch.object(rfq_rule, "_", lambda text: text).start()
		self.addCleanup(patch.stopall)
		fake.get_cached_value.side_effect = (
			lambda doctype, name, *a, **k: self.enabled if doctype == "Company" else self.items.get(name)
		)
		fake.db.get_value.side_effect = lambda doctype, name, *a, **k: self.records.get((doctype, name))
		fake.bold.side_effect = str
		fake.throw.side_effect = lambda message, **k: (_ for _ in ()).throw(Blocked(message))

	def po(self, *rows, supplier="SUP-1", state="Draft", before=None):
		return FakePO(
			company="AlanTech",
			supplier=supplier,
			workflow_state=state,
			before=before,
			items=[NS(idx=i, item_code=code, supplier_quotation_item=link) for i, (code, link) in enumerate(rows, 1)],
		)

	def assertBlocked(self, doc):
		with self.assertRaises(Blocked):
			rfq_rule.validate(doc)

	def test_stock_item_without_quotation_is_blocked(self):
		with self.assertRaises(Blocked) as error:
			rfq_rule.validate(self.po(("STOCK", None)))
		self.assertIn("STOCK", str(error.exception))
		self.assertIn("Create an RFQ", str(error.exception))

	def test_quotation_from_rfq_is_allowed(self):
		rfq_rule.validate(self.po(("STOCK", "SQI-1")))

	def test_service_and_exempt_items_are_allowed(self):
		rfq_rule.validate(self.po(("SERVICE", None), ("EXEMPT", None)))

	def test_setting_off_allows_everything(self):
		self.enabled = 0
		rfq_rule.validate(self.po(("STOCK", None)))

	def test_only_the_failing_row_is_reported(self):
		with self.assertRaises(Blocked) as error:
			rfq_rule.validate(self.po(("STOCK", "SQI-1"), ("STOCK", None)))
		self.assertIn("Row 2", str(error.exception))
		self.assertNotIn("Row 1", str(error.exception))

	def test_quotation_without_rfq_is_blocked(self):
		self.records["Supplier Quotation Item", "SQI-1"].request_for_quotation = None
		self.assertBlocked(self.po(("STOCK", "SQI-1")))

	def test_link_to_another_item_is_blocked(self):
		self.records["Supplier Quotation Item", "SQI-1"].item_code = "OTHER"
		self.assertBlocked(self.po(("STOCK", "SQI-1")))

	def test_draft_or_cancelled_quotation_is_blocked(self):
		for docstatus in (0, 2):
			self.records["Supplier Quotation", "SQ-1"].docstatus = docstatus
			self.assertBlocked(self.po(("STOCK", "SQI-1")))

	def test_another_supplier_is_blocked(self):
		self.assertBlocked(self.po(("STOCK", "SQI-1"), supplier="SUP-2"))

	def test_cancelled_rfq_is_blocked(self):
		self.records["Request for Quotation", "RFQ-1"] = 2
		self.assertBlocked(self.po(("STOCK", "SQI-1")))

	def test_rejecting_is_allowed(self):
		before = NS(get=lambda key: "Pending Operations Approval")
		rfq_rule.validate(self.po(("STOCK", None), state="Rejected", before=before))

	def test_saving_an_already_rejected_po_is_checked(self):
		before = NS(get=lambda key: "Rejected")
		self.assertBlocked(self.po(("STOCK", None), state="Rejected", before=before))
		