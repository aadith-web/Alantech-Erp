# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.lead_form_layout import HAS_QUOTATION, NO_ADDRESS, has_quotation


class TestLeadAnalytics(IntegrationTestCase):
	def test_campaign_first_then_medium(self):
		meta = frappe.get_meta("Lead")
		names = [f.fieldname for f in meta.fields]
		section = meta.get_field("utm_analytics_section")
		self.assertFalse(section.hidden)
		self.assertEqual(section.label, "Marketing")
		at = names.index("utm_analytics_section")
		self.assertEqual(names[at + 1 : at + 4], ["utm_campaign", "column_break_gkxo", "utm_medium"])
		self.assertEqual(len(names), len(set(names)))

	def test_form_order(self):
		names = [f.fieldname for f in frappe.get_meta("Lead").fields]
		shown = [
			"first_name", "last_name", "lead_name", "enquiry_description", "job_title", "lead_owner", "status",
			"qualification_status", "email_id", "website", "mobile_no", "whatsapp_no", "phone", "company_name", "industry",
			"territory", "no_of_employees", "annual_revenue", "utm_campaign", "utm_medium", "utm_source", "address_line1", "city",
			"state", "country", "address_html", "qualified_by", "qualified_on",
		]
		self.assertEqual([f for f in names if f in shown], shown)

	def test_address_fields_until_there_is_an_address(self):
		meta = frappe.get_meta("Lead")
		names = [f.fieldname for f in meta.fields]
		for fieldname in ("address_line1", "city", "state", "country"):
			self.assertEqual(meta.get_field(fieldname).depends_on, NO_ADDRESS, fieldname)
		at = names.index("address_section")
		self.assertFalse([f for f in meta.fields[at + 1 : names.index("contact_html")] if f.fieldtype == "Section Break"])

	def test_qualification_is_read_only(self):
		meta = frappe.get_meta("Lead")
		for fieldname in ("qualification_status", "qualified_by", "qualified_on"):
			self.assertEqual(meta.get_field(fieldname).read_only, 1, fieldname)
		for fieldname in ("qualification_status", "qualified_by", "qualified_on", "qualification_tab"):
			self.assertEqual(meta.get_field(fieldname).depends_on, HAS_QUOTATION, fieldname)

	def test_has_quotation(self):
		lead = frappe.get_all("Lead", pluck="name", limit=1)[0]
		customer = frappe.get_all("Customer", pluck="name", limit=1)[0]
		frappe.db.set_value("Quotation", {"party_name": customer}, "docstatus", 2)
		frappe.db.set_value("Customer", customer, "lead_name", lead)
		self.assertFalse(has_quotation(lead))
		row = frappe.new_doc("Quotation")
		row.update({"name": "TEST-LQ-1", "quotation_to": "Customer", "party_name": customer, "docstatus": 0})
		row.db_insert()
		self.assertTrue(has_quotation(lead))
		frappe.db.set_value("Quotation", "TEST-LQ-1", "docstatus", 2)
		self.assertFalse(has_quotation(lead))

	def test_no_empty_address_box_on_a_new_lead(self):
		row = frappe.get_meta("Lead").get_field("alt_address_row_3")
		if row:
			self.assertEqual(row.depends_on, "eval:!doc.__islocal")
