# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""User and role management for HR Manager, HR User and Managing Director
(ClickUp https://app.clickup.com/t/14yr2e5942j; alantech_erp/setup/user_management.py).

Covers: the rights on the Users sidebar DocTypes, the Users workspace / report, the Users module
and User / Role Management links only for user managers, and the guards
(admin roles given or removed, System Manager users changed, admin roles in a Role Profile, the
admin roles themselves) for a manager, not for a System Manager.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_user_management

Data: users p12.um.*@example.com and Role Profile "_P12 UM Profile", deleted before and after.
"""

from unittest.mock import patch

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.setup import designation_roles as dr
from alantech_erp.setup import user_management as um

PREFIX = "p12.um."
PROFILE = "_P12 UM Profile"


def _email(key):
	return f"{PREFIX}{key}@example.com"


def cleanup():
	frappe.set_user("Administrator")
	for user in frappe.get_all("User", filters={"name": ["like", f"{PREFIX}%"]}, pluck="name"):
		frappe.delete_doc("User", user, ignore_permissions=True, force=True)
	if frappe.db.exists("Role Profile", PROFILE):
		frappe.delete_doc("Role Profile", PROFILE, ignore_permissions=True, force=True)
	frappe.db.commit()


def make_user(key, roles):
	frappe.set_user("Administrator")
	email = _email(key)
	if frappe.db.exists("User", email):
		return email
	frappe.get_doc({
		"doctype": "User",
		"email": email,
		"first_name": key,
		"send_welcome_email": 0,
		"roles": [{"role": r} for r in roles if frappe.db.exists("Role", r)],
	}).insert(ignore_permissions=True)
	return email


class TestUserManagementSpec(UnitTestCase):
	def test_grants_are_outside_the_designation_matrix(self):
		"""designation_roles rebuilds only matrix DocTypes, so it never removes these rows."""
		matrix = set()
		for spec in dr.load_spec().values():
			matrix.update(spec["doctypes"])
		self.assertEqual(set(um.GRANTS) & matrix, set())

	def test_admin_roles(self):
		self.assertIn("System Manager", um.ADMIN_ROLES)
		self.assertIn("Administrator", um.ADMIN_ROLES)
		for role in um.ROLES:
			self.assertNotIn(role, um.ADMIN_ROLES)


class TestUserManagement(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cleanup()
		um.execute()
		cls.managers = {role: make_user(role.lower().replace(" ", ""), ["Employee", role]) for role in um.ROLES}
		cls.admin = make_user("admin", ["System Manager"])
		cls.plain = make_user("plain", ["Employee"])
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		cleanup()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_01_rights(self):
		for role, user in self.managers.items():
			with self.subTest(role=role):
				for doctype, ptype in (
					("User", "create"), ("User", "write"), ("Role", "write"), ("Role", "create"),
					("Role Profile", "create"), ("User Group", "delete"), ("User Permission", "create"),
					("Permission Inspector", "read"), ("Activity Log", "read"), ("Access Log", "read"),
				):
					self.assertTrue(frappe.has_permission(doctype, ptype, user=user), f"{doctype} {ptype}")
				self.assertFalse(frappe.has_permission("User", "delete", user=user))
				self.assertFalse(frappe.has_permission("Role", "delete", user=user))
				self.assertFalse(frappe.has_permission("User Type", "write", user=user))
		self.assertFalse(frappe.has_permission("User", "create", user=self.plain))

	def test_02_roles_part_of_user_form(self):
		"""Level 1 (Roles, Role Profiles) is writable, so the form shows the roles editor."""
		rows = frappe.get_all("Custom DocPerm", filters={"parent": "User", "role": "HR Manager", "permlevel": 1}, fields=["read", "write"])
		self.assertEqual([(r.read, r.write) for r in rows], [(1, 1)])

	def test_03_workspace_and_report(self):
		for role in um.ROLES:
			with self.subTest(role=role):
				self.assertIn(role, frappe.get_all("Has Role", filters={"parent": "Users", "parenttype": "Workspace"}, pluck="role"))
				custom = frappe.db.get_value("Custom Role", {"report": "User Doctype Permissions"})
				self.assertIn(role, frappe.get_all("Has Role", filters={"parent": custom, "parenttype": "Custom Role"}, pluck="role"))

	def test_04_manager_creates_user_and_gives_roles(self):
		frappe.set_user(self.managers["HR Manager"])
		doc = frappe.get_doc({
			"doctype": "User", "email": _email("new"), "first_name": "New", "send_welcome_email": 0,
			"roles": [{"role": "Leave Approver"}, {"role": "HR User"}],
		}).insert()
		self.assertTrue({"Leave Approver", "HR User"} <= {r.role for r in doc.roles})
		doc.append("roles", {"role": "Sales User"})
		doc.save()
		self.assertIn("Sales User", frappe.get_roles(doc.name))

	def test_05_manager_cannot_give_admin_roles(self):
		frappe.set_user(self.managers["HR User"])
		for role in ("System Manager", "Workspace Manager"):
			with self.subTest(role=role):
				doc = frappe.get_doc("User", self.plain)
				doc.append("roles", {"role": role})
				self.assertRaises(um.AdminRoleError, doc.save)
		frappe.set_user(self.managers["Managing Director"])
		doc = frappe.get_doc({
			"doctype": "User", "email": _email("sm"), "first_name": "SM", "send_welcome_email": 0,
			"roles": [{"role": "System Manager"}],
		})
		self.assertRaises(um.AdminRoleError, doc.insert)

	def test_06_manager_cannot_change_system_manager_user(self):
		frappe.set_user(self.managers["HR Manager"])
		doc = frappe.get_doc("User", self.admin)
		doc.enabled = 0
		self.assertRaises(um.AdminRoleError, doc.save)
		doc = frappe.get_doc("User", self.admin)
		doc.set("roles", [r for r in doc.roles if r.role != "System Manager"])
		self.assertRaises(um.AdminRoleError, doc.save)

	def test_07_role_profile(self):
		frappe.set_user(self.managers["HR Manager"])
		doc = frappe.get_doc({"doctype": "Role Profile", "role_profile": PROFILE, "roles": [{"role": "Employee"}]}).insert()
		doc.append("roles", {"role": "HR User"})
		doc.save()
		doc.append("roles", {"role": "System Manager"})
		self.assertRaises(um.AdminRoleError, doc.save)

	def test_08_admin_roles_themselves(self):
		frappe.set_user(self.managers["HR Manager"])
		doc = frappe.get_doc("Role", "System Manager")
		doc.home_page = "/desk"
		self.assertRaises(um.AdminRoleError, doc.save)
		doc = frappe.get_doc("Role", "Sales User")
		doc.save()  # an ordinary role: allowed

	def test_09_system_manager_unrestricted(self):
		frappe.set_user(self.admin)
		doc = frappe.get_doc("User", self.plain)
		doc.append("roles", {"role": "Workspace Manager"})
		doc.save()
		self.assertIn("Workspace Manager", frappe.get_roles(self.plain))

	def test_10_desk_only_for_user_managers(self):
		"""Frappe shares each user's own User record with them; that alone gives no Users module."""
		from frappe.boot import get_bootinfo

		links = [
			{"label": "User Management", "link_type": "List", "target": "User"},
			{"label": "Role Management", "link_type": "List", "target": "Role"},
			{"label": "Departments", "link_type": "List", "target": "Department"},
		]
		for user, manager in ((self.plain, False), (self.managers["HR User"], True), (self.admin, True)):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertEqual(um.is_user_manager(), manager)
				boot = get_bootinfo()
				if not manager:
					self.assertTrue(frappe.has_permission("User", "read"))  # the share of their own record
				um.extend_bootinfo(boot)
				self.assertEqual(um.SIDEBAR in (boot.get("module_sidebars") or {}), manager)
				labels = [link["label"] for link in um.home_links("settings", list(links))]
				self.assertEqual("User Management" in labels, manager)
				self.assertEqual("Role Management" in labels, manager)
				self.assertIn("Departments", labels)

	def test_11_hr_and_payroll_sidebar(self):
		"""HR & Payroll > Users & Roles: there for HR, not for anyone else."""
		from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar

		wanted = {"Users & Roles", "User Management", "Role Management"}
		for user, manager in ((self.managers["HR Manager"], True), (self.managers["HR User"], True), (self.plain, False)):
			with self.subTest(user=user):
				items = [dict(i) for i in resolve_sidebar(um.HR_SIDEBAR, "Administrator").items]
				boot = frappe._dict(module_sidebars={um.HR_SIDEBAR: {"module": "HR and Payroll", "items": items}})
				frappe.set_user(user)
				with patch("alantech_erp.setup.sidebar_permissions._rebuild_routing"):
					um.extend_bootinfo(boot)
				frappe.set_user("Administrator")
				labels = {i.get("label") for i in boot.module_sidebars[um.HR_SIDEBAR]["items"]}
				self.assertEqual(wanted & labels, wanted if manager else set())
				self.assertIn("Settings", labels)
