# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Probation ending reminder (alantech_erp/hr/probation.py, ClickUp 14yr2e58rwp).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_probation_alerts

Unit: the daily job is registered. Integration (existing active employees, dates set in a savepoint
that is rolled back): an employee whose Confirmation Date is within 30 days gets one bell notification
(+ email) to each HR Manager and the department head and one ToDo for the department head; nothing is
repeated on the next run; dates outside the window and Left employees are ignored; Reports To is used
when the department has no Leave Approver; a changed Confirmation Date sends a new reminder.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.hr import probation
from alantech_erp.hr.probation import CONFIRMATION, send_probation_alerts


class UnitTestProbationSchedule(UnitTestCase):
	def test_daily_job_registered(self):
		self.assertIn("alantech_erp.hr.probation.send_probation_alerts", frappe.get_hooks("scheduler_events")["daily"])


class IntegrationTestProbationAlerts(IntegrationTestCase):
	def setUp(self):
		from alantech_erp.alantech.doctype.document.test_document import make_user

		frappe.set_user("Administrator")
		frappe.db.savepoint("probation_alerts")
		self.addCleanup(frappe.db.rollback, save_point="probation_alerts")

		employees = frappe.get_all("Employee", filters={"status": "Active"}, pluck="name", order_by="creation", limit=3)
		if len(employees) < 3:
			self.skipTest("Need three active employees")
		self.emp, manager, head_emp = employees
		# only our employee is inside the window
		frappe.db.sql(f"update tabEmployee set {CONFIRMATION} = null where name != %s", self.emp)
		self.department = frappe.db.get_value("Employee", self.emp, "department")
		if not self.department:
			self.skipTest("The employee needs a department")

		self.hr = make_user("_test-prob-hr@example.com", ["HR Manager"])
		self.head = make_user("_test-prob-head@example.com", ["Employee"], head_emp)
		self.manager = make_user("_test-prob-manager@example.com", ["Employee"], manager)
		frappe.db.set_value("Employee", self.emp, {"reports_to": manager, CONFIRMATION: add_days(today(), 20)})
		frappe.db.delete("Department Approver", {"parent": self.department, "parentfield": "leave_approvers"})
		frappe.get_doc({"doctype": "Department Approver", "parenttype": "Department", "parent": self.department,
			"parentfield": "leave_approvers", "approver": self.head, "idx": 1}).db_insert()

	def todos(self):
		return frappe.get_all("ToDo", filters={"reference_type": "Employee", "reference_name": self.emp,
			"description": ["like", f"{probation.TODO_PREFIX}%"]}, pluck="allocated_to")

	def notified(self, user):
		return frappe.db.count("Notification Log", {"for_user": user, "document_type": "Employee",
			"document_name": self.emp, "subject": ["like", "Probation ending%"]})

	def test_reminds_hr_and_department_head_once(self):
		self.assertEqual(send_probation_alerts(), [self.emp])
		self.assertEqual(self.todos(), [self.head])
		self.assertEqual((self.notified(self.hr), self.notified(self.head)), (1, 1))
		self.assertEqual(self.notified(self.manager), 0)  # Reports To only when there is no department head

		self.assertEqual(send_probation_alerts(), [])  # next day: nothing repeated
		self.assertEqual(self.todos(), [self.head])
		self.assertEqual(self.notified(self.hr), 1)

	def test_closed_todo_still_prevents_repeat(self):
		send_probation_alerts()
		frappe.db.set_value("ToDo", {"reference_name": self.emp, "reference_type": "Employee"}, "status", "Closed")
		self.assertEqual(send_probation_alerts(), [])

	def test_reports_to_when_no_department_head(self):
		frappe.db.delete("Department Approver", {"parent": self.department, "parentfield": "leave_approvers"})
		send_probation_alerts()
		self.assertEqual(self.todos(), [self.manager])
		self.assertEqual(self.notified(self.manager), 1)

	def test_outside_window_or_left_ignored(self):
		for date in (add_days(today(), 31), add_days(today(), -1)):
			frappe.db.set_value("Employee", self.emp, CONFIRMATION, date)
			self.assertEqual(send_probation_alerts(), [])
		frappe.db.set_value("Employee", self.emp, {CONFIRMATION: add_days(today(), 5), "status": "Left"})
		self.assertEqual(send_probation_alerts(), [])
		self.assertEqual(self.todos(), [])

	def test_changed_confirmation_date_reminds_again(self):
		send_probation_alerts()
		frappe.db.set_value("Employee", self.emp, CONFIRMATION, add_days(today(), 28))  # probation extended
		self.assertEqual(send_probation_alerts(), [self.emp])
		self.assertEqual(len(self.todos()), 2)

	def test_email_queued_when_outgoing_email_set_up(self):
		from alantech_erp.alantech.doctype.document.document import email_configured

		if not email_configured():
			self.skipTest("No outgoing Email Account")
		before = frappe.db.count("Email Queue", {"message": ["like", "%Probation%"]})
		send_probation_alerts()
		self.assertGreaterEqual(frappe.db.count("Email Queue", {"message": ["like", "%Probation%"]}) - before, 2)
