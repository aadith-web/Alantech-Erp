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
			status = "Lost" if stage == "Revised required" else "Open"  # Zoho CRM's mapping
			self.assertEqual(self.after(state, docstatus), (stage, stage, status), state)

	def test_revision_is_lost_until_it_moves_on(self):
		self.set_deal("Negotiation/Review")
		values = lambda: frappe.db.get_value("Opportunity", DEAL, ["status", "probability", "alt_forecast_category", "opportunity_amount"])
		self.after("Revision Requested", 2)
		self.assertEqual(values(), ("Lost", 0, "Omitted", 100))
		self.after("Draft", 0, amended_from="X", grand_total=150, base_grand_total=150)  # the new version: its amount
		self.assertEqual(values(), ("Lost", 0, "Omitted", 150))
		self.after("Pending Manager Approval", 0, amended_from="X", grand_total=150, base_grand_total=150)
		self.assertEqual(values(), ("Open", 75, "Pipeline", 150))
		# Set as Lost on the Deal itself, with a reason: stays lost
		self.set_deal("Revised required", "Lost")
		reason = frappe.get_doc({"doctype": "Opportunity Lost Reason Detail", "parent": DEAL, "parenttype": "Opportunity", "parentfield": "lost_reasons", "idx": 1})
		reason.db_insert()
		self.addCleanup(frappe.db.delete, "Opportunity Lost Reason Detail", {"parent": DEAL})
		self.assertEqual(self.after("Pending Manager Approval", 0)[2], "Lost")

	def test_zoho_mapping(self):
		from alantech_erp.sales.forecast import stage_defaults, stage_status

		self.assertEqual({s: (stage_defaults(s)[1], stage_status(s)) for s in SALES_STAGES}, {
			"Qualification": (10, "Open"), "Revised required": (0, "Lost"), "Cancelled": (0, "Lost"),
			"Identify Decision Makers": (60, "Open"), "Proposal/Price Quote": (75, "Open"), "Negotiation/Review": (90, "Open"),
			"Closed Won": (100, "Open"), "Closed Lost": (0, "Lost"), "Closed-Lost to Competition": (0, "Lost")})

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
