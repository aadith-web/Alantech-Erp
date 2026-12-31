# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer -> Deal -> Estimation -> Quotation, one active at a time (sales/deal_flow.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales import deal_flow as flow
from alantech_erp.sales.quotation import sync_deal

CUSTOMER = "TEST-FLOW Customer"


class TestDealFlow(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("deal_flow")
		self.addCleanup(frappe.db.rollback, save_point="deal_flow")
		customer = frappe.new_doc("Customer")
		customer.update({"customer_name": CUSTOMER, "customer_type": "Company", "default_currency": "INR"})
		customer.name = CUSTOMER
		customer.db_insert()
		self.customer = customer.name

	def deal(self, stage="Qualification", status="Open"):
		doc = flow.make_deal(self.customer)
		self.assertEqual((doc.opportunity_from, doc.party_name), ("Customer", self.customer))
		doc.name = frappe.generate_hash(length=10)
		doc.update({"sales_stage": stage, "status": status, "opportunity_amount": 0})
		doc.db_insert()
		return doc.name

	def estimation(self, deal, docstatus):
		doc = flow.make_estimation(deal)
		self.assertEqual((doc.customer, doc.opportunity), (self.customer, deal))
		doc.name = frappe.generate_hash(length=10)
		doc.docstatus = docstatus
		doc.db_insert()
		return doc.name

	def quotation(self, deal, **values):
		doc = frappe.new_doc("Quotation")
		doc.update({"quotation_to": "Customer", "party_name": self.customer, "opportunity": deal, "status": "Draft", **values})
		doc.name = frappe.generate_hash(length=10)
		doc.db_insert()
		return doc

	def test_one_running_deal(self):
		self.assertTrue(flow.customer_state(self.customer)["can_create"])
		deal = self.deal()
		for stage, status, free in (
			("Qualification", "Open", False), ("Revised required", "Lost", False), ("Closed Won", "Converted", False),
			("Closed Lost", "Lost", True), ("Closed-Lost to Competition", "Lost", True), ("Cancelled", "Lost", True),
			("Qualification", "Closed", True),
		):
			frappe.db.set_value("Opportunity", deal, {"sales_stage": stage, "status": status})
			self.assertEqual(flow.customer_state(self.customer)["can_create"], free, stage)
		frappe.db.set_value("Opportunity", deal, {"sales_stage": "Qualification", "status": "Open"})
		self.assertRaises(frappe.ValidationError, flow.make_deal, self.customer)

	def test_quotation_of_the_deal(self):
		deal = self.deal()
		self.assertTrue(flow.deal_state(deal)["can_quote"])
		self.assertEqual(flow.make_quotation(deal).opportunity, deal)
		quotation = self.quotation(deal)
		state = flow.deal_state(deal)
		self.assertEqual((state["can_quote"], state["can_estimate"], state["quotation"]), (False, False, quotation.name))
		self.assertRaises(frappe.ValidationError, flow.make_quotation, deal)
		for values, free in (
			({"docstatus": 1, "status": "Lost"}, True), ({"docstatus": 1, "status": "Open"}, False),
			({"docstatus": 2, "status": "Cancelled"}, True),
			({"docstatus": 2, "status": "Cancelled", "workflow_state": "Revision Requested"}, False),
		):
			frappe.db.set_value("Quotation", quotation.name, values)
			self.assertEqual(flow.deal_state(deal)["can_quote"], free, values)
		frappe.db.set_value("Quotation", quotation.name, {"docstatus": 2, "workflow_state": None})
		frappe.db.set_value("Opportunity", deal, "status", "Converted")
		self.assertFalse(flow.deal_state(deal)["can_quote"])

	def test_estimation_of_the_deal(self):
		deal = self.deal()
		est = self.estimation(deal, 0)
		state = flow.deal_state(deal)
		self.assertEqual((state["can_quote"], state["can_estimate"], state["estimation"]), (True, False, est))
		self.assertRaises(frappe.ValidationError, flow.make_quotation, deal)  # still a draft
		frappe.db.set_value("Estimation", est, "docstatus", 1)
		self.quotation(deal, alt_estimation=est, docstatus=1, status="Lost")
		self.assertTrue(flow.deal_state(deal)["can_estimate"])

	def test_new_quotation_opens_a_lost_deal(self):
		deal = self.deal("Closed Lost", "Lost")
		old = self.quotation(deal, docstatus=1, status="Lost", grand_total=50)
		frappe.db.set_value("Opportunity", deal, "alt_quotation", old.name)
		new = self.quotation(deal, grand_total=80, base_grand_total=80)
		values = lambda: tuple(frappe.db.get_value("Opportunity", deal, ["status", "alt_quotation", "opportunity_amount"]))
		sync_deal(new)  # only saved again: the Deal stays lost
		self.assertEqual(values()[0], "Lost")
		new.flags.in_insert = True
		sync_deal(new)
		self.assertEqual(values(), ("Open", new.name, 80))
		sync_deal(old)  # the lost one saved again
		self.assertEqual(values(), ("Open", new.name, 80))

	def test_lost_deal_stays_closed_when_there_is_a_new_one(self):
		old = self.deal("Closed Lost", "Lost")
		self.assertTrue(flow.deal_state(old)["can_quote"])
		self.deal()
		self.assertFalse(flow.deal_state(old)["can_quote"])
		self.assertRaises(frappe.ValidationError, flow.make_quotation, old)

	def test_quotation_of_the_customer_goes_to_its_deal(self):
		deal = self.deal()
		doc = frappe.new_doc("Quotation")
		doc.update({"quotation_to": "Customer", "party_name": self.customer})
		flow.link_quotation(doc)
		self.assertEqual(doc.opportunity, deal)
		self.quotation(deal)  # the Deal has one now
		doc.opportunity = None
		flow.link_quotation(doc)
		self.assertFalse(doc.opportunity)
		doc.update({"opportunity": deal, "party_name": "Other"})
		flow.link_quotation(doc)
		self.assertFalse(doc.opportunity)

	def test_deal_made_after_the_quotation(self):
		quotation = self.quotation(None, grand_total=500, base_grand_total=500)
		doc = flow.make_deal(self.customer)
		flow.deal_before_insert(doc)
		self.assertEqual((doc.alt_quotation, doc.opportunity_amount), (quotation.name, 500))
		doc.name = frappe.generate_hash(length=10)
		doc.db_insert()
		flow.deal_after_insert(doc)
		self.assertEqual(frappe.db.get_value("Quotation", quotation.name, "opportunity"), doc.name)
		self.quotation(None)
		self.quotation(None)
		other = flow.frappe.new_doc("Opportunity")
		other.update({"opportunity_from": "Customer", "party_name": self.customer})
		flow.deal_before_insert(other)  # two: the user says which
		self.assertFalse(other.alt_quotation)

	def test_quotation_keeps_expected_turnover_current(self):
		deal = self.deal()
		sync_deal(self.quotation(deal, grand_total=1000, base_grand_total=1000))
		amount, probability, turnover = frappe.db.get_value(
			"Opportunity", deal, ["opportunity_amount", "probability", "alt_expected_revenue"]
		)
		self.assertEqual((amount, turnover), (1000, 10 * probability))
