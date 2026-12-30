# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase


class TestLeadAnalytics(IntegrationTestCase):
	def test_campaign_first_then_medium(self):
		meta = frappe.get_meta("Lead")
		names = [f.fieldname for f in meta.fields]
		section = meta.get_field("utm_analytics_section")
		self.assertFalse(section.hidden)
		self.assertEqual(section.label, "Lead Analytics")
		at = names.index("utm_analytics_section")
		self.assertEqual(names[at + 1 : at + 4], ["utm_campaign", "column_break_gkxo", "utm_medium"])
		self.assertEqual(len(names), len(set(names)))

	def test_no_empty_address_box_on_a_new_lead(self):
		row = frappe.get_meta("Lead").get_field("alt_address_row_3")
		if row:
			self.assertEqual(row.depends_on, "eval:!doc.__islocal")
