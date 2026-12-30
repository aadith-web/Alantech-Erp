# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Industry and Territory are mandatory on a Lead saved by a person (setup/lead_mandatory.py)."""

import json

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.lead_mandatory import FIELDS


class TestLeadMandatory(IntegrationTestCase):
	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()

	def _save(self, by_user=True, **values):
		doc = {
			"doctype": "Lead", "first_name": "TEST-LM", "company_name": "TEST-LM Co", "enquiry_description": "50 KLD STP",
			"email_id": "test-lm@example.com", "mobile_no": "+91-9847055009", **values,
		}
		frappe.local.form_dict = frappe._dict(doc=json.dumps(doc)) if by_user else frappe._dict()
		return frappe.get_doc(doc).insert(ignore_mandatory=True)

	def test_form_marks_them(self):
		for fieldname in FIELDS:
			df = frappe.get_meta("Lead").get_field(fieldname)
			self.assertTrue(df.mandatory_depends_on)
			self.assertFalse(df.hidden)
		self.assertFalse(frappe.get_meta("Lead").get_field("territory").default)

	def test_person_must_enter_both(self):
		industry = frappe.get_all("Industry Type", pluck="name", limit=1)[0]
		territory = frappe.get_all("Territory", pluck="name", limit=1)[0]
		for values in ({}, {"industry": industry}, {"territory": territory}):
			with self.assertRaises(frappe.MandatoryError, msg=str(values)):
				self._save(**{"industry": None, "territory": None, **values})
		self.assertTrue(self._save(industry=industry, territory=territory).name)

	def test_background_lead_is_saved_without_them(self):
		self.assertTrue(self._save(by_user=False, industry=None, territory=None).name)
