# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""One role and one role profile per designation, rights from alantech_designation_permissions.xlsx
(ClickUp 14yr2e5942j / 14yr2e59435; alantech_erp/setup/designation_roles.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_designation_roles
"""

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.setup import designation_roles as dr

TEST_USER = "p-desig.role@example.com"


def _spec():
	return dr.load_spec()


def _matrix_doctypes(designation):
	spec = _spec()[designation]["doctypes"]
	return {
		dt: words
		for dt, words in spec.items()
		if dt not in dr.REPORT_ROWS and frappe.db.exists("DocType", dt) and not frappe.get_meta(dt).istable
	}


class TestDesignationRights(UnitTestCase):
	def test_read_adds_listing_flags(self):
		rights = dr.designation_rights("Lead", ["read"])
		self.assertEqual(rights, {"read": 1, "select": 1, "report": 1, "print": 1, "email": 1})

	def test_write_adds_export_and_share(self):
		rights = dr.designation_rights("Lead", ["read", "write", "create"])
		self.assertEqual(rights["export"], 1)
		self.assertEqual(rights["share"], 1)
		self.assertNotIn("delete", rights)

	def test_submit_rights_dropped_on_non_submittable(self):
		rights = dr.designation_rights("Lead", ["read", "submit", "cancel", "amend"])
		self.assertFalse({"submit", "cancel", "amend"} & set(rights))

	def test_amend_implies_cancel_on_submittable(self):
		rights = dr.designation_rights("Leave Application", ["read", "submit", "amend"])
		self.assertEqual((rights["submit"], rights["cancel"], rights["amend"]), (1, 1, 1))

	def test_single_has_no_create_or_delete(self):
		rights = dr.designation_rights("HR Settings", ["read", "write", "create", "delete"])
		self.assertEqual((rights.get("create"), rights.get("delete"), rights["write"]), (None, None, 1))


class TestDisabledRoles(UnitTestCase):
	"""Roles the app's own code names must stay enabled (ClickUp 14yr2e5942j, Role list clean-up)."""

	def test_roles_used_by_code_are_not_disabled(self):
		from alantech_erp.sales import approval_routing
		from alantech_erp.setup import loan_permissions, uniform_issue

		used = {step["role"] for flow in approval_routing.DEFAULT_FLOWS.values() for step in flow.values()}
		used |= set(approval_routing.DEFAULT_SUBMITTER.values())
		used |= {role for _dt, role in uniform_issue.SELECT_ACCESS}
		used |= {role for dt, role, _lvl in loan_permissions.PERMISSIONS if dt == "Loan Disbursement"}
		used |= dr.PROTECTED_ROLES | dr.PROCESS_ROLES | {"Prepared Report User"}
		self.assertEqual(used & set(dr.DISABLED_ROLES), set())

	def test_disabled_roles_are_disabled_on_site(self):
		for role in dr.DISABLED_ROLES:
			if frappe.db.exists("Role", role) and not dr._holders(role):
				with self.subTest(role=role):
					self.assertEqual(frappe.db.get_value("Role", role, "disabled"), 1)


class TestDesignationRoles(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.count("Company"):
			raise cls.skipTest(cls, "needs a Company")
		dr.execute()
		cls.designations = dr._designations(_spec())

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_every_designation_has_role_and_profile(self):
		for d in self.designations:
			self.assertTrue(frappe.db.exists("Role", {"name": d, "disabled": 0}), d)
			roles = frappe.get_all("Has Role", filters={"parent": d, "parenttype": "Role Profile"}, pluck="role")
			self.assertIn(d, roles)
			self.assertIn("Employee", roles)
			self.assertEqual(frappe.db.get_value("Designation", d, "alt_role_profile"), d)

	def test_unused_default_roles_disabled_and_kept_roles_enabled(self):
		for role in dr.DISABLED_ROLES:
			if frappe.db.exists("Role", role):
				self.assertEqual(frappe.db.get_value("Role", role, "disabled"), 1, role)
		for role in ("System Manager", "Guest", "Website Manager", "Workspace Manager", "Employee", "Leave Approver"):
			self.assertEqual(frappe.db.get_value("Role", role, "disabled"), 0, role)

	def test_no_old_profiles_left(self):
		self.assertFalse(frappe.get_all("Role Profile", filters={"name": ("like", dr.OLD_PROFILE_PREFIX + "%")}))
		for p in dr.DEFAULT_PROFILES:
			if frappe.db.exists("Role Profile", p):
				self.assertTrue(frappe.db.exists("User Role Profile", {"role_profile": p}), p)

	def _needs(self):
		"""Rights added to the matrix (setup/role_needs.py)."""
		return dr.role_needs.collect(_spec(), self.designations)

	def test_custom_docperm_rows_match_matrix(self):
		needs = self._needs()
		for d in self.designations:
			for doctype, words in _matrix_doctypes(d).items():
				want = dr.designation_rights(doctype, words)
				row = frappe.db.get_value(
					"Custom DocPerm", {"parent": doctype, "role": d, "permlevel": 0}, list(dr.RIGHTS), as_dict=True
				)
				for right in dr.RIGHTS:
					got = (row or {}).get(right) or 0
					added = right in needs.get(doctype, {}).get(d, ())
					self.assertEqual(got, 1 if added else want.get(right, 0), f"{d} {doctype}.{right}")

	def test_other_roles_only_select_on_matrix_doctypes(self):
		keep = dr.PROTECTED_ROLES | dr.PORTAL_ROLES | dr.SELF_SERVICE_ROLES | set(self.designations)
		for doctype in ("Lead", "Opportunity", "Employee"):
			for r in frappe.get_all("Custom DocPerm", filters={"parent": doctype, "permlevel": 0}, fields=["role", "read", "write", "delete"]):
				if r.role in keep or doctype in dr.WORKFLOW_ROWS.get(r.role, ()):
					continue
				self.assertEqual((r.read, r.write, r.delete), (0, 0, 0), f"{doctype} {r.role}")

	def test_approver_rows_cannot_delete(self):
		for role, doctypes in dr.WORKFLOW_ROWS.items():
			for doctype in doctypes:
				for r in frappe.get_all("Custom DocPerm", filters={"parent": doctype, "role": role}, fields=["create", "delete"]):
					self.assertEqual((r.create, r.delete), (0, 0), f"{role} {doctype}")

	def test_execute_is_idempotent(self):
		before = frappe.db.count("Custom DocPerm")
		dr.execute()
		self.assertEqual(frappe.db.count("Custom DocPerm"), before)

	def test_user_on_profile_gets_matrix_rights(self):
		designation = next(
			(d for d in self.designations if "System Manager" not in dr.profile_roles(d) and _matrix_doctypes(d)), None
		)
		if not designation:
			self.skipTest("no designation without System Manager")
		if not frappe.db.exists("User", TEST_USER):
			frappe.get_doc({"doctype": "User", "email": TEST_USER, "first_name": "Desig Role", "send_welcome_email": 0}).insert(
				ignore_permissions=True
			)
		self.assertTrue(dr.set_user_profile(TEST_USER, designation))
		roles = set(frappe.get_roles(TEST_USER))
		self.assertIn(designation, roles)

		needs = self._needs()
		frappe.set_user(TEST_USER)
		for doctype, words in _matrix_doctypes(designation).items():
			want = dr.designation_rights(doctype, words)
			for role in roles:
				want.update(dict.fromkeys(needs.get(doctype, {}).get(role, ()), 1))
			for right in ("read", "write", "create", "delete"):
				self.assertEqual(
					bool(frappe.has_permission(doctype, right)), bool(want.get(right)), f"{designation} {doctype}.{right}"
				)

	def test_profile_set_by_hand_is_not_replaced(self):
		if not frappe.db.exists("User", TEST_USER):
			frappe.get_doc({"doctype": "User", "email": TEST_USER, "first_name": "Desig Role", "send_welcome_email": 0}).insert(
				ignore_permissions=True
			)
		frappe.get_doc({"doctype": "Role Profile", "role_profile": "P-Desig Hand Made", "roles": [{"role": "Employee"}]}).insert(
			ignore_permissions=True
		)
		user = frappe.get_doc("User", TEST_USER)
		user.set("role_profiles", [{"role_profile": "P-Desig Hand Made"}])
		user.save(ignore_permissions=True)
		self.assertFalse(dr.set_user_profile(TEST_USER, self.designations[0]))

	def test_employee_self_service_rows_kept(self):
		"""Every profile holds Employee: its own-record rows (apply for leave / a loan) stay."""
		self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "Leave Application", "role": "Employee", "create": 1}))
		self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "Loan Application", "role": "Employee", "create": 1}))


class TestSalesRolesHaveNoHr(IntegrationTestCase):
	def test_hr_comes_from_employee(self):
		from alantech_erp.setup import designation_roles as dr

		for doctype, rights in dr.HR_BY_EMPLOYEE.items():
			rows = frappe.get_meta(doctype).permissions
			sales = {r.role for r in rows if r.role in dr.SALES_ROLES and (r.read or r.write or r.create)}
			self.assertFalse(sales, doctype)
			for right in rights:
				self.assertTrue(any(r.get(right) for r in rows if r.role == "Employee" and not r.permlevel), f"{doctype} {right}")
