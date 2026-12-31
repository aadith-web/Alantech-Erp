# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer form layout (setup/customer_layout.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.customer_layout import ACCOUNTS_ONLY


class TestCustomerLayout(IntegrationTestCase):
	def setUp(self):
		self.meta = frappe.get_meta("Customer")
		self.order = [df.fieldname for df in self.meta.fields]

	def _tab(self, fieldname):
		tab = None
		for df in self.meta.fields:
			if df.fieldtype == "Tab Break":
				tab = df.fieldname
			if df.fieldname == fieldname:
				return tab

	def test_industry_is_in_details(self):
		self.assertEqual(self._tab("industry"), "details_tab")
		self.assertEqual(self.order.index("industry"), self.order.index("territory") + 1)

	def test_more_info(self):
		for fieldname in ("lead_name", "opportunity_name", "website", "customer_details"):
			self.assertEqual(self._tab(fieldname), "more_info_tab", fieldname)

	def test_accounts_and_settings_conditions(self):
		for fieldname in ACCOUNTS_ONLY:
			self.assertIn("Accounts User", self.meta.get_field(fieldname).depends_on)
		tabs = [df.fieldname for df in self.meta.fields if df.fieldtype == "Tab Break"]
		self.assertEqual(tabs[0], "details_tab")
		self.assertEqual(tabs[tabs.index("more_info_tab") + 1], "overview_tab")
		self.assertEqual(self.meta.get_field("tax_id").depends_on, "eval:doc.alt_tax_type=='Overseas'")
		self.assertEqual(self.meta.get_field("settings_tab").depends_on, 'eval:!doc.__islocal && frappe.user.has_role("System Manager")')

	def test_the_fields_of_other_tabs_stay(self):
		for fieldname, tab in (("credit_limits", "accounting_tab"), ("disabled", "settings_tab"), ("sales_team", "sales_team_tab")):
			self.assertEqual(self._tab(fieldname), tab, fieldname)

	def test_last_name_of_an_individual_is_optional(self):
		self.assertTrue(self.meta.get_field("alt_first_name").mandatory_depends_on)
		self.assertFalse(self.meta.get_field("alt_last_name").mandatory_depends_on)
		from alantech_erp.sales.customer import fill_individual_name

		doc = frappe.new_doc("Customer")
		doc.update({"customer_type": "Individual", "alt_first_name": "Ahmed"})
		fill_individual_name(doc)
		self.assertEqual(doc.customer_name, "Ahmed")
