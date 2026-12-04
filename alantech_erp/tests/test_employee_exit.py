# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee status rules (setup/employee_exit.py): Active on create, Suspend / Deactivate /
Activate from the list row actions (HR only), Left once the Relieving Date has come.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_exit

Unit: which employees have exited. Integration: on save, the daily job, the row actions.
Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup.employee_exit import has_exited, mark_exited_employees, set_employee_status

PREFIX = "TEST-EEXIT"


class UnitTestHasExited(UnitTestCase):
	def test_has_exited(self):
		doc = lambda **v: frappe._dict({"status": "Active", **v})  # noqa: E731
		self.assertTrue(has_exited(doc(relieving_date=today())))
		self.assertTrue(has_exited(doc(relieving_date=add_days(today(), -3))))
		self.assertTrue(has_exited(doc(relieving_date=today(), status="Suspended")))
		self.assertTrue(has_exited(doc(relieving_date=today(), status="Inactive")))
		self.assertFalse(has_exited(doc(relieving_date=add_days(today(), 1))))
		self.assertFalse(has_exited(doc()))
		self.assertFalse(has_exited(doc(relieving_date=today(), status="Left")))


class IntegrationTestEmployeeStatus(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("eexit")
		self.addCleanup(frappe.db.rollback, save_point="eexit")
		self.company = frappe.db.get_value("Company", {}, "name")

	def make(self, **values):
		return frappe.get_doc({
			"doctype": "Employee",
			"first_name": f"{PREFIX} {frappe.generate_hash(length=5)}",
			"gender": "Male",
			"date_of_birth": "1990-01-15",
			"date_of_joining": add_days(today(), -400),
			"company": self.company,
			"create_user_automatically": 0,
			**values,
		}).insert(ignore_permissions=True)

	def status(self, doc):
		return frappe.db.get_value("Employee", doc.name, "status")

	def test_created_active(self):
		self.assertEqual(self.make(status="Suspended").status, "Active")
		self.assertEqual(self.make(status="Inactive").status, "Active")

	def test_relieving_date_reached_on_save(self):
		doc = self.make()
		doc.relieving_date = today()
		doc.save(ignore_permissions=True)
		self.assertEqual(self.status(doc), "Left")

	def test_future_relieving_date_then_daily_job(self):
		doc = self.make(relieving_date=add_days(today(), 5))
		staying = self.make()  # no Relieving Date: never changed by the daily job
		not_yet = self.make(relieving_date=add_days(today(), 5))
		self.assertEqual(doc.status, "Active")
		# the date comes: set directly, as time passing would
		frappe.db.set_value("Employee", doc.name, "relieving_date", today())
		frappe.db.commit = lambda: None  # keep the test inside its savepoint
		self.addCleanup(delattr, frappe.db, "commit")
		mark_exited_employees()
		self.assertEqual(self.status(doc), "Left")
		self.assertEqual(self.status(staying), "Active")
		self.assertEqual(self.status(not_yet), "Active")

	def test_row_actions(self):
		doc = self.make()
		self.assertEqual(set_employee_status(doc.name, "suspend"), "Suspended")
		self.assertEqual(self.status(doc), "Suspended")
		self.assertEqual(set_employee_status(doc.name, "deactivate"), "Inactive")
		self.assertEqual(self.status(doc), "Inactive")
		self.assertEqual(set_employee_status(doc.name, "activate"), "Active")
		self.assertEqual(self.status(doc), "Active")
		with self.assertRaises(frappe.ValidationError):
			set_employee_status(doc.name, "delete")

	def test_left_cannot_be_changed(self):
		doc = self.make()
		doc.relieving_date = today()
		doc.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			set_employee_status(doc.name, "activate")

	def test_row_actions_hr_only(self):
		doc = self.make()
		user = frappe.db.get_value(
			"Has Role", {"role": "Employee", "parenttype": "User", "parent": ["not in", ["Administrator"]]}, "parent"
		)
		roles = set(frappe.get_roles(user))
		if roles & {"HR Manager", "HR User", "System Manager"}:
			self.skipTest("no non-HR user on this site")
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			set_employee_status(doc.name, "suspend")
