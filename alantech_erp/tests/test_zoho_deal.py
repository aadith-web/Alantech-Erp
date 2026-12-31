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

	def test_expected_revenue(self):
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
