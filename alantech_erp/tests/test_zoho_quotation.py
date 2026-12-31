# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Quotation as Zoho CRM's Quote (setup/zoho_quotation.py, sales/quote_stage.py). Rolled back."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.sales import quote_stage as qs
from alantech_erp.setup import item_tax_form as itf
from alantech_erp.setup import zoho_quotation as zq
from alantech_erp.tests.test_quotation_approval import TestQuotationApproval


class TestZohoQuotation(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		TestQuotationApproval.prepare_data(cls)

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("zoho_quotation")
		self.addCleanup(frappe.db.rollback, save_point="zoho_quotation")

	def quotation(self, **values):
		return frappe.get_doc({"doctype": "Quotation", "quotation_to": "Customer", "party_name": self.customer,
			"company": self.company, "currency": self.currency, "conversion_rate": 1, "transaction_date": nowdate(),
			"valid_till": add_days(nowdate(), 30), "items": [{"item_code": "TEST-QA-ITEM", "qty": 2, "rate": 100}], **values}).insert()

	def set_state(self, doc, state, docstatus, **values):
		frappe.db.set_value("Quotation", doc.name, {"workflow_state": state, "docstatus": docstatus, **values})
		doc = frappe.get_doc("Quotation", doc.name)
		qs.on_change(doc)
		return doc.alt_quote_stage

	def test_filled_when_not_given(self):
		doc = self.quotation()
		self.assertEqual((doc.alt_subject, doc.alt_quote_stage, doc.alt_team, doc.alt_carrier),
			("Offer for TEST-QA-ITEM", "Draft", "Alantech India", "Sea Freight"))
		doc = self.quotation(alt_subject="Membranes", alt_carrier="DHL", alt_quote_stage="Order Won")
		self.assertEqual((doc.alt_subject, doc.alt_carrier, doc.alt_quote_stage), ("Membranes", "DHL", "Draft"))

	def test_stage_follows_the_flow(self):
		doc = self.quotation()
		for state, docstatus, values, stage in (
			("Pending Manager Approval", 0, {}, "Draft"),
			("Approved", 0, {}, "Draft"),
			("Sent to Client", 1, {"status": "Open"}, "Open"),
			("Sent to Client", 1, {"alt_quote_stage": "On Hold"}, "On Hold"),
			("Client Approved", 1, {}, "Confirmed"),
			("Client Approved", 1, {"status": "Ordered"}, "Order Won"),
			("Client Approved", 1, {"status": "Open"}, "Confirmed"),  # the order was cancelled
			("Lost", 1, {"status": "Lost"}, "Order Lost"),
			("Lost", 1, {"status": "Lost", "alt_lost_as": "Cancelled"}, "Cancelled"),
			("Revision Requested", 2, {}, "Revised"),
		):
			self.assertEqual(self.set_state(doc, state, docstatus, **values), stage, (state, values))

	def test_salesperson_picks_while_with_the_client(self):
		doc = self.quotation()
		self.set_state(doc, "Sent to Client", 1, status="Open")
		for picked, stage in (("Negotiation", "Negotiation"), ("Final offer submission", "Final offer submission"), ("Order Won", "Open")):
			doc = frappe.get_doc("Quotation", doc.name)
			doc.alt_quote_stage = picked
			doc.save()
			self.assertEqual(frappe.db.get_value("Quotation", doc.name, "alt_quote_stage"), stage)

	def test_deal_of_another_customer(self):
		other = frappe.get_doc({"doctype": "Opportunity", "opportunity_from": "Customer", "party_name": "Somebody", "status": "Open"})
		other.name = "TEST-ZQ-DEAL"
		other.db_insert()
		with self.assertRaisesRegex(frappe.ValidationError, "is for"):
			self.quotation(opportunity=other.name)

	def test_list_price_and_discount(self):
		doc = self.quotation(items=[{"item_code": "TEST-QA-ITEM", "qty": 2, "price_list_rate": 100, "discount_percentage": 10}])
		self.assertEqual((doc.items[0].rate, doc.total), (90, 180))

	def test_discount_before_tax(self):
		account = frappe.db.get_value("Account", {"company": self.company, "is_group": 0, "root_type": "Liability", "account_type": ["in", ["", "Tax"]]})
		doc = self.quotation(discount_amount=50, taxes=[{"charge_type": "On Net Total", "account_head": account, "description": "Tax", "rate": 10}])
		self.assertEqual((doc.total, doc.total_taxes_and_charges, doc.grand_total), (200, 15, 165))

	def test_layout(self):
		meta = frappe.get_meta("Quotation")
		names = [df.fieldname for df in meta.fields]
		# the total and the tax details are placed by setup/item_tax_form.py (tests/test_item_taxes.py)
		moved = {*itf.BESIDE["Quotation"], *itf.LEFT, *itf.RIGHT, *itf.TAX_DETAILS, *itf.PANEL["Quotation"], itf.TAX_SECTION}
		placed = [f for f in zq.LAYOUT if f in names and f not in moved]
		self.assertEqual([f for f in names if f in placed], placed)
		self.assertEqual(len(names), len(set(names)))
		self.assertEqual(names[-1], "connections_tab")
		# nothing that would stop the next change in Customize Form
		self.assertEqual([df.fieldname for df in meta.fields if df.hidden and df.reqd and not df.default], [])

	def test_deal_name_is_read_only(self):
		self.assertEqual(frappe.get_meta("Quotation").get_field("opportunity").read_only, 1)
