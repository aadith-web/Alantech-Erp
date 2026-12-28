# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""User list: an employee sees only their own User record; user managers see every user
(setup/user_management.py, user_query_conditions). Link fields to User still find everyone.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_user_list_access

Data: _test-ul-* users, rolled back with the test class.
"""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.desk.search import search_link

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		).insert(ignore_permissions=True)
	frappe.get_doc("User", email).add_roles(*roles)
	return email


def at_path(path):
	return patch.object(frappe.local, "request", SimpleNamespace(path=path), create=True)


class TestUserListAccess(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employee = make_user("_test-ul-emp@example.com", ["Employee", "Accounts Executive"])
		cls.other = make_user("_test-ul-other@example.com", ["Employee"])
		cls.hr = make_user("_test-ul-hr@example.com", ["HR Manager"])
		cls.admin = make_user("_test-ul-admin@example.com", ["System Manager"])

	def setUp(self):
		self.addCleanup(frappe.set_user, "Administrator")

	def names(self, **kwargs):
		return frappe.get_list("User", pluck="name", limit_page_length=0, **kwargs)

	def test_employee_sees_only_own_record(self):
		frappe.set_user(self.employee)
		self.assertEqual(self.names(), [self.employee])
		self.assertEqual(self.names(filters={"name": self.other}), [])

	def test_user_managers_see_everyone(self):
		for user in (self.hr, self.admin, "Administrator"):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertLessEqual({self.employee, self.other, self.hr, self.admin}, set(self.names()))

	def test_employee_cannot_open_another_user(self):
		frappe.set_user(self.employee)
		self.assertTrue(frappe.get_doc("User", self.employee).has_permission("read"))
		self.assertFalse(frappe.get_doc("User", self.other).has_permission("read"))

	def test_link_field_still_finds_other_users(self):
		frappe.set_user(self.employee)
		with at_path("/api/method/frappe.desk.search.search_link"):
			for query in (None, "frappe.core.doctype.user.user.user_query"):
				with self.subTest(query=query):
					found = [r["value"] for r in search_link("User", self.other, query=query)]
					self.assertIn(self.other, found)

	def test_cmd_parameter_does_not_open_the_list(self):
		frappe.set_user(self.employee)
		with (
			at_path("/api/resource/User"),
			patch.dict(frappe.local.form_dict, {"cmd": "frappe.desk.search.search_link"}),
		):
			self.assertEqual(self.names(), [self.employee])
