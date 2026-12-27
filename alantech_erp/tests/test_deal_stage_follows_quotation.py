# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Deal Sales Stage from its Quotation, with Zoho CRM's nine stages (sales/deal.py, sales/quotation.py sync_deal)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales import LOST_STAGES, SALES_STAGES
from alantech_erp.sales.deal import sales_stage_for, stage_exists
from alantech_erp.sales.quotation import sync_deal

DEAL = "TEST-STAGE-DEAL"


class TestDealStageFollowsQuotation(IntegrationTestCase):
	def setUp(self):
		active = patch("alantech_erp.sales.deal.workflow_is_active", return_value=True)
		active.start()
		self.addCleanup(active.stop)
		doc = frappe.get_doc({"doctype": "Opportunity", "sales_stage": "Qualification", "status": "Open", "opportunity_amount": 100})
		doc.name = DEAL
		doc.db_insert()
		self.addCleanup(frappe.db.delete, "Opportunity", {"name": DEAL})

	def quotation(self, state, docstatus=1, **values):
		return frappe._dict({"doctype": "Quotation", "name": "TEST-STAGE-Q", "opportunity": DEAL, "workflow_state": state,
			"docstatus": docstatus, "grand_total": 100, "base_grand_total": 100, **values})

	def after(self, *args, **values):
		sync_deal(self.quotation(*args, **values))
		return frappe.db.get_value("Opportunity", DEAL, ["sales_stage", "alt_deal_stage", "status"])

	def set_deal(self, stage, status="Open"):
		frappe.db.set_value("Opportunity", DEAL, {"sales_stage": stage, "alt_deal_stage": stage, "status": status})

	def test_all_stages_are_there(self):
		self.assertEqual(len(SALES_STAGES), 9)
		self.assertTrue(all(stage_exists(s) for s in SALES_STAGES))

	def test_the_flow(self):
		for state, docstatus, stage in (
			("Pending Manager Approval", 0, "Proposal/Price Quote"),
			("Rejected", 0, "Qualification"),
			("Approved", 0, "Proposal/Price Quote"),
			("Sent to Client", 1, "Negotiation/Review"),
			("Revision Requested", 2, "Revised required"),
			("Sent to Client", 1, "Negotiation/Review"),
			("Client Approved", 1, "Closed Won"),
		):
			self.assertEqual(self.after(state, docstatus), (stage, stage, "Open"), state)

	def test_lost_as(self):
		for lost_as in LOST_STAGES:
			self.set_deal("Negotiation/Review")
			self.assertEqual(self.after("Lost", alt_lost_as=lost_as), (lost_as, lost_as, "Lost"))
		self.assertEqual(sales_stage_for(self.quotation("Lost")), "Closed Lost")
		self.assertEqual(sales_stage_for(self.quotation("Lost", competitors=[1])), "Closed-Lost to Competition")

	def test_picked_by_hand(self):
		self.set_deal("Identify Decision Makers")
		self.assertEqual(self.after("Draft", 0)[0], "Identify Decision Makers")
		self.assertEqual(self.after("Pending Manager Approval", 0)[0], "Proposal/Price Quote")
		self.set_deal("Cancelled", "Lost")
		self.assertEqual(self.after("Sent to Client")[0], "Cancelled")
		self.assertEqual(self.after("Lost")[0], "Cancelled")
