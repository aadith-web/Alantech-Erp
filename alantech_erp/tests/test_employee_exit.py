# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee status rules (setup/employee_exit.py): Active on create, Suspend / Deactivate /
Activate from the list row actions (HR only), Left once the Relieving Date has come.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_exit

Unit: which employees have exited. Integration: on save, the hourly job, the row actions, and
(ClickUp 14yr2e595dg) no access once relieved: login refused, user disabled when Left is refused.
Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup.employee_exit import (
	block_exited_login,
	has_exited,
	login_block_reason,
	mark_exited_employees,
	set_employee_status,
)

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


class IntegrationTestRelievedAccess(IntegrationTestCase):
	"""ClickUp 14yr2e595dg: a relieved employee keeps no access."""

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("eexit_access")
		self.addCleanup(frappe.db.rollback, save_point="eexit_access")
		self.company = frappe.db.get_value("Company", {}, "name")
		frappe.db.commit = lambda: None  # the hourly job commits: keep the test inside its savepoint
		self.addCleanup(delattr, frappe.db, "commit")

	def make_user(self):
		email = f"{PREFIX.lower()}-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc({"doctype": "User", "email": email, "first_name": PREFIX, "send_welcome_email": 0,
			"user_type": "System User"}).insert(ignore_permissions=True)
		return email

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

	def test_login_refused_once_relieving_date_comes(self):
		user = self.make_user()
		doc = self.make(user_id=user)
		self.assertIsNone(login_block_reason(user))
		# the date comes while the status is still Active (job not run yet)
		frappe.db.set_value("Employee", doc.name, "relieving_date", today())
		self.assertEqual(login_block_reason(user), "Left")
		with self.assertRaises(frappe.AuthenticationError):
			block_exited_login(frappe._dict(user=user))
		self.assertIsNone(login_block_reason("Administrator"))

	def test_future_relieving_date_still_logs_in(self):
		user = self.make_user()
		self.make(user_id=user, relieving_date=add_days(today(), 3))
		self.assertIsNone(login_block_reason(user))
		block_exited_login(frappe._dict(user=user))  # no error

	def test_left_on_save_disables_user(self):
		user = self.make_user()
		doc = self.make(user_id=user)
		doc.relieving_date = today()
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Employee", doc.name, "status"), "Left")
		self.assertEqual(frappe.db.get_value("User", user, "enabled"), 0)

	def test_left_not_blocked_by_missing_profile_fields(self):
		doc = self.make()  # no department, designation, grade ... (an old / imported record)
		other = self.make()
		frappe.flags.alt_check_employee_required = True
		self.addCleanup(setattr, frappe.flags, "alt_check_employee_required", False)
		doc.relieving_date = today()
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Employee", doc.name, "status"), "Left")
		# an Active employee is still asked for them
		other.first_name = other.first_name + " x"
		with self.assertRaises(frappe.MandatoryError):
			other.save(ignore_permissions=True)

	def test_job_disables_user_when_reportees_block_left(self):
		user = self.make_user()
		manager = self.make(user_id=user)
		self.make(reports_to=manager.name)  # Active reportee: ERPNext refuses Left
		frappe.db.set_value("Employee", manager.name, "relieving_date", today())
		hr = frappe.get_all("Has Role", filters={"role": "HR Manager", "parenttype": "User",
			"parent": ["not in", ["Administrator"]]}, pluck="parent")
		mark_exited_employees()
		self.assertEqual(frappe.db.get_value("Employee", manager.name, "status"), "Active")
		self.assertEqual(frappe.db.get_value("User", user, "enabled"), 0)
		notes = frappe.get_all("Notification Log", filters={"document_type": "Employee",
			"document_name": manager.name}, pluck="for_user")
		if hr:
			self.assertTrue(notes)
		# the next run does not notify again
		mark_exited_employees()
		self.assertEqual(len(frappe.get_all("Notification Log", filters={"document_type": "Employee",
			"document_name": manager.name})), len(notes))
