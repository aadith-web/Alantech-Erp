# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Enquiry Description is mandatory on a Lead saved by a person (setup/enquiry_description.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_lead_enquiry_description
"""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

LEAD = {
	"doctype": "Lead", "first_name": "TEST-ED", "company_name": "TEST-ED Co", "status": "Lead",
	"email_id": "test-ed@example.com", "mobile_no": "+91-9847055001",
}


class TestLeadEnquiryDescription(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()

	def _save(self, doc, by_user=True):
		frappe.local.form_dict = frappe._dict(doc=json.dumps(doc)) if by_user else frappe._dict()
		return frappe.get_doc(doc).insert(ignore_mandatory=True)

	def test_form_marks_it_mandatory(self):
		self.assertTrue(frappe.get_meta("Lead").get_field("enquiry_description").mandatory_depends_on)

	def test_person_must_enter_it(self):
		for text in (None, "", "   "):
			with self.assertRaises(frappe.MandatoryError):
				self._save({**LEAD, "enquiry_description": text})
		more = {f: frappe.get_all(d, pluck="name", limit=1)[0] for f, d in (("industry", "Industry Type"), ("territory", "Territory"))}
		self.assertTrue(self._save({**LEAD, **more, "enquiry_description": "50 KLD STP"}).name)

	def test_background_lead_is_saved_without_it(self):
		lead = self._save(LEAD, by_user=False)
		lead.reload()
		lead.save(ignore_permissions=True)  # e.g. its status moves when a customer is made
		self.assertFalse(lead.enquiry_description)


class TestLabel(TestCase):
	def test_label_on_every_form(self):
		for doctype in ("Lead", "Customer", "Opportunity", "Quotation"):
			self.assertEqual(frappe.get_meta(doctype).get_label("enquiry_description"), "Enquiry/Description")
