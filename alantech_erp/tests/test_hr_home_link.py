# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""/desk home HR & Payroll card: HR Manager Dashboard for HR Managers / HR Users (hr_and_payroll/home.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.hr_and_payroll.home import DASHBOARD_ROUTE, home_links

API = "alantech_branding.alantech_branding.doctype.alantech_home_settings.alantech_home_settings.get_home_config"


def card():
	return {"label": "HR & Payroll", "link_type": "Workspace", "target": "HR & Payroll"}


def user_with(role, without=()):
	users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	for user in users:
		if user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
			continue
		if not set(without).intersection(frappe.get_roles(user)):
			return user


class TestHrHomeLink(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def _as(self, user):
		if not user:
			self.skipTest("no such user on this site")
		frappe.set_user(user)

	def test_hr_manager_gets_dashboard(self):
		self._as(user_with("HR Manager"))
		link = home_links("modules", [card()])[0]
		self.assertEqual((link["link_type"], link["target"]), ("URL", DASHBOARD_ROUTE))

	def test_hr_user_gets_dashboard(self):
		self._as(user_with("HR User", without=("HR Manager",)))
		link = home_links("modules", [card()])[0]
		self.assertEqual((link["link_type"], link["target"]), ("URL", DASHBOARD_ROUTE))

	def test_other_user_keeps_workspace(self):
		self._as(user_with("Employee", without=("HR Manager", "HR User", "System Manager")))
		link = home_links("modules", [card()])[0]
		self.assertEqual((link["link_type"], link["target"]), ("Workspace", "HR & Payroll"))

	def test_other_cards_and_sections_untouched(self):
		self._as(user_with("HR Manager"))
		crm = {"label": "CRM", "link_type": "Workspace", "target": "crm"}
		self.assertEqual(home_links("modules", [dict(crm)])[0], crm)
		self.assertEqual(home_links("quick_actions", [card()])[0], card())

	def test_home_config_uses_hook(self):
		self._as(user_with("HR Manager"))
		modules = frappe.get_attr(API)()["modules"]
		hr = [m for m in modules if m["label"] == "HR & Payroll"]
		if not hr:
			self.skipTest("no HR & Payroll card in Alantech Home Settings")
		self.assertEqual(hr[0]["target"], DASHBOARD_ROUTE)
