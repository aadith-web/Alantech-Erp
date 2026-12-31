# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The Deal form like Zoho's Deal (setup/zoho_deal.py)."""

import json

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import zoho_deal as zd


class TestZohoDeal(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_layout(self):
		meta = frappe.get_meta("Opportunity")
		order = [df.fieldname for df in meta.fields]
		wanted = [f for f in zd.LAYOUT if meta.get_field(f)]
		self.assertEqual([f for f in order if f in wanted], wanted)
		self.assertEqual((meta.get_field("title").label, meta.get_field("title").hidden), ("Deal Name", 0))
		for fieldname in ("organization_details_section", "more_info", "section_break_14", "alt_deal_stage", "first_response_time"):
			self.assertTrue(meta.get_field(fieldname).hidden, fieldname)
		for fieldname in ("status", "party_name", "sales_stage", "company", "transaction_date"):
			self.assertFalse(meta.get_field(fieldname).hidden, fieldname)

	def test_the_app_does_not_reset_the_layout(self):
		with open(frappe.get_app_path("alantech_erp", "fixtures", "property_setter.json")) as f:
			self.assertNotIn("Opportunity-main-field_order", [d["name"] for d in json.load(f)])

	def test_expected_turnover(self):
		self.assertEqual(frappe.get_meta("Opportunity").get_label(zd.EXPECTED), "Expected Turnover")
		doc = frappe._dict(opportunity_amount=200000, probability=35)
		self.assertEqual(zd.expected(doc), 70000)
		deal = frappe.new_doc("Opportunity")
		deal.update({"opportunity_amount": 1000, "probability": 10})
		zd.set_expected(deal)
		self.assertEqual(deal.get(zd.EXPECTED), 100)

	def test_enquiry_description_is_on_the_lead_only(self):
		for doctype, hidden in (("Lead", 0), ("Customer", 1), ("Opportunity", 1), ("Quotation", 1)):
			self.assertEqual(frappe.get_meta(doctype).get_field("enquiry_description").hidden, hidden, doctype)
		self.assertFalse(frappe.get_meta("Sales Order").has_field("enquiry_description"))

	def test_no_internal_details(self):
		meta = frappe.get_meta("Opportunity")
		names = [df.fieldname for df in meta.fields]
		self.assertEqual(meta.get_field("alt_internal_tab").hidden, 1)
		self.assertEqual(meta.get_field("status").read_only, 1)
		self.assertEqual(meta.get_field("probability").read_only, 1)
		for fieldname in ("transaction_date", "status", "alt_quotation"):
			self.assertLess(names.index(fieldname), names.index("alt_internal_tab"), fieldname)

	def test_campaign_source_only_with_lead_source_campaign(self):
		self.assertEqual(frappe.get_meta("Opportunity").get_field("utm_campaign").depends_on, "eval:doc.utm_source=='Campaign'")

	def _deal(self, **values):
		doc = frappe.get_doc({"doctype": "Opportunity", "opportunity_amount": 1000, "probability": 40, "sales_stage": "Negotiation/Review", **values})
		return doc

	def _saved(self, before, **values):
		doc = self._deal(**{**before, **values})
		doc._doc_before_save = self._deal(**before)
		zd.set_expected(doc, "validate")
		return doc.get(zd.EXPECTED)

	def test_expected_turnover_can_be_typed(self):
		auto, typed = {zd.EXPECTED: 400}, {zd.EXPECTED: 700}
		self.assertEqual(self._saved(auto, **typed), 700)
		self.assertEqual(self._saved(typed, opportunity_amount=2000), 700)  # stays as typed
		self.assertEqual(self._saved(auto, opportunity_amount=2000), 800)  # not typed: follows the amount
		self.assertEqual(self._saved(typed, sales_stage="Qualification"), 700)
		self.assertEqual(self._saved(auto, **typed, alt_quotation="X"), 400)

	def test_expected_turnover_condition(self):
		df = frappe.get_meta("Opportunity").get_field(zd.EXPECTED)
		self.assertEqual((frappe.utils.cint(df.read_only), df.read_only_depends_on), (0, zd.EXPECTED_LOCKED))
