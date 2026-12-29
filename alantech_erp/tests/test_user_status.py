# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""User list Status = the form's Enabled field (setup/user_management.py, public/js/user_list.js).

HR and System Manager enable / disable users; an employee cannot, not even on their own record
(which Frappe shares with them for writing), but reads their own status.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_user_status

Data: _test-us-* users, rolled back with the test class.
"""

import frappe
from frappe.client import set_value

from alantech_erp.setup.user_management import get_user_status
from alantech_erp.tests.test_user_list_access import make_user

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestUserStatus(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.employee = make_user("_test-us-emp@example.com", ["Employee"])
		cls.other = make_user("_test-us-other@example.com", ["Employee"])
		cls.admin = make_user("_test-us-admin@example.com", ["System Manager"])
		cls.managers = [
			make_user("_test-us-hrm@example.com", ["HR Manager"]),
			make_user("_test-us-hru@example.com", ["HR User"]),
			cls.admin,
		]

	def setUp(self):
		self.addCleanup(frappe.set_user, "Administrator")

	def enabled(self, user):
		return frappe.db.get_value("User", user, "enabled")

	def test_managers_disable_and_enable(self):
		for manager in self.managers:
			for value in (0, 1):
				with self.subTest(manager=manager, value=value):
					frappe.set_user(manager)
					set_value("User", self.other, "enabled", str(value))  # as the request sends it
					self.assertEqual(self.enabled(self.other), value)

	def test_employee_cannot_change_status(self):
		frappe.set_user(self.employee)
		for user in (self.employee, self.other):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				set_value("User", user, "enabled", "0")
			self.assertEqual(self.enabled(user), 1)

	def test_employee_still_edits_own_profile(self):
		frappe.set_user(self.employee)
		set_value("User", self.employee, "bio", "hello")
		self.assertEqual(frappe.db.get_value("User", self.employee, "bio"), "hello")

	def test_hr_cannot_disable_a_system_manager(self):
		frappe.set_user(self.managers[0])
		with self.assertRaises(frappe.PermissionError):
			set_value("User", self.admin, "enabled", "0")

	def test_system_code_still_disables(self):
		frappe.set_user(self.employee)
		doc = frappe.get_doc("User", self.other)
		doc.enabled = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(self.enabled(self.other), 0)
		frappe.db.set_value("User", self.other, "enabled", 1)

	def test_employee_reads_only_own_status(self):
		frappe.set_user(self.employee)
		self.assertEqual(get_user_status([self.employee, self.other]), {self.employee: 1})
