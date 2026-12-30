# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.quotation import qualify_lead
from alantech_erp.setup.lead_qualification import FIELDS, execute


class TestLeadQualification(IntegrationTestCase):
	def test_fields_are_read_only(self):
		execute()
		for fieldname in FIELDS:
			self.assertEqual(frappe.get_meta("Lead").get_field(fieldname).read_only, 1)

	def test_accepted_quotation_still_fills_them(self):
		execute()
		lead = frappe.get_doc({
			"doctype": "Lead", "first_name": "TEST-LQ", "company_name": "TEST-LQ", "enquiry_description": "RO plant",
			"email_id": "test-lq@example.com", "mobile_no": "+91-9847055123",
			"notes": [{"note": "RO plant"}],
		}).insert(ignore_permissions=True)
		self.assertEqual(lead.qualification_status, "Unqualified")
		customer = frappe.get_all("Customer", pluck="name", limit=1)[0]
		frappe.db.set_value("Customer", customer, "lead_name", lead.name)
		qualify_lead(frappe._dict(doctype="Quotation", name="TEST-LQ", quotation_to="Customer", party_name=customer, owner="Administrator"))
		lead.reload()
		self.assertEqual((lead.qualification_status, lead.qualified_by), ("Qualified", "Administrator"))
		self.assertTrue(lead.qualified_on)

	def test_section_is_not_shown_on_a_new_lead(self):
		# Qualified By and On; the Qualification Status is with the Lead's Status (setup/lead_form_layout.py)
		section = frappe.get_meta("Lead").get_field("qualification_tab")
		self.assertIn("alt_has_quotation", section.depends_on)  # never on a new Lead
