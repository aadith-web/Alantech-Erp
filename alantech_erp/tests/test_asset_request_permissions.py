# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""HR can pick Asset Category / Asset on an Asset Request (ClickUp 14yr2e58tdm).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_asset_request_permissions

Checks the rights setup/asset_request_permissions.py gives (SELECT only, no READ) and that the Link
search the form makes works for a user holding only the role: HR User / HR Manager on Asset Category
and Asset, Employee on Asset Category only. Users with the role are taken from the site (skipped when
there are none). Nothing is written.
"""

import frappe
from frappe.desk.search import search_link
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.asset_request_permissions import GRANTS, execute


def user_with_only(role):
	"""An enabled user whose roles include `role` but no role that already reads the doctypes."""
	strong = {"System Manager", "Accounts User", "Accounts Manager", "Quality Manager", "Item Manager",
		"Stock User", "Stock Manager"}
	for user in frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"):
		if user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
			continue
		if not strong & set(frappe.get_roles(user)):
			return user
	return None


class IntegrationTestAssetRequestPermissions(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_rows_are_select_only(self):
		execute()  # idempotent: create-only
		for doctype, roles in GRANTS.items():
			for role in roles:
				perm = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0},
					["select", "read", "write", "create", "delete"], as_dict=True)
				self.assertTrue(perm, f"{role} on {doctype}")
				self.assertEqual((perm.select, perm.read, perm.write, perm.create, perm.delete), (1, 0, 0, 0, 0))

	def test_standard_rows_kept(self):
		roles = set(frappe.get_all("Custom DocPerm", filters={"parent": "Asset Category"}, pluck="role"))
		self.assertTrue({"Accounts User", "Accounts Manager"} <= roles)

	def check(self, role, doctype, allowed):
		user = user_with_only(role)
		if not user:
			self.skipTest(f"No user with {role} only")
		frappe.set_user(user)
		self.assertEqual(bool(frappe.has_permission(doctype, "select")), allowed, f"{user} select {doctype}")
		self.assertFalse(frappe.has_permission(doctype, "read"), f"{user} must not read {doctype}")
		if allowed:
			search_link(doctype, "")  # the Link field's search: no Permission Error
		else:
			with self.assertRaises(frappe.PermissionError):
				search_link(doctype, "")

	def test_hr_manager_picks_category_and_asset(self):
		self.check("HR Manager", "Asset Category", True)
		self.check("HR Manager", "Asset", True)

	def test_hr_user_picks_category_and_asset(self):
		self.check("HR User", "Asset Category", True)
		self.check("HR User", "Asset", True)

	def test_employee_picks_category_not_asset(self):
		user = None
		for u in frappe.get_all("Has Role", filters={"role": "Employee", "parenttype": "User"}, pluck="parent"):
			if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled") \
					and set(frappe.get_roles(u)) <= {"Employee", "All", "Guest", "Desk User"}:
				user = u
				break
		if not user:
			self.skipTest("No user with only the Employee role")
		frappe.set_user(user)
		search_link("Asset Category", "")
		self.assertFalse(frappe.has_permission("Asset", "select"))
		self.assertFalse(frappe.has_permission("Asset Category", "read"))
