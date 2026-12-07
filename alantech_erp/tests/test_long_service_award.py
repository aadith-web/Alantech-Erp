# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Long Service Award: daily job for 10, 15, 20, 25 and 30 years (alantech/doctype/long_service_award,
ClickUp 14yr2e58rxb).

Covered: milestone dates; the daily job creates one Draft per reached milestone (not the next one,
not inactive employees), notifies HR Managers, and creates nothing when run again (also after a
Reject); one record per employee + milestone; a milestone not reached is refused; workflow on
Status: HR Manager approves (HR User may not), Mark Awarded by HR User sets the Award Date, Reject,
Cancel, no submit around Approve; the job is in the daily scheduler.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_long_service_award

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, add_years, getdate, today

from alantech_erp.alantech.doctype.long_service_award import long_service_award as lsa
from alantech_erp.tests.test_employee_notice_period import make_user

NOT_ALLOWED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestLongServiceAward(UnitTestCase):
	def test_milestone_date(self):
		self.assertEqual(lsa.milestone_date("2016-03-15", 10), getdate("2026-03-15"))
		self.assertEqual(lsa.milestone_date("2016-02-29", 10), getdate("2026-02-28"))

	def test_scheduled_daily(self):
		self.assertIn(f"{lsa.__name__}.create_awards", frappe.get_hooks("scheduler_events")["daily"])


class IntegrationTestLongServiceAward(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		employees = frappe.get_all("Employee", filters={"status": "Active"}, pluck="name", limit=2, order_by="creation asc")
		if len(employees) < 2:
			raise cls.skipTest(cls, "Need 2 active employees")
		cls.emp, cls.other = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("lsa_test")
		self.addCleanup(frappe.db.rollback, save_point="lsa_test")
		self.addCleanup(frappe.set_user, "Administrator")
		lsa.execute()
		frappe.db.delete(lsa.DOCTYPE)
		self.hr_manager = make_user("_test-lsa-hrm@example.com", ["HR Manager"])
		self.hr_user = make_user("_test-lsa-hru@example.com", ["HR User"])
		# 15 years and 1 day of service today; 20 years only in 5 years
		frappe.db.set_value("Employee", self.emp, "date_of_joining", add_days(add_years(today(), -15), -1))

	def awards(self, employee=None):
		return sorted(frappe.get_all(lsa.DOCTYPE, filters={"employee": employee or self.emp}, pluck="milestone_years"), key=int)

	def act(self, user, name, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc(lsa.DOCTYPE, name), action)
		finally:
			frappe.set_user("Administrator")

	# --- daily job -------------------------------------------------------------------------------

	def test_job_creates_once(self):
		created = lsa.create_awards()
		self.assertEqual(self.awards(), ["10", "15"])
		doc = frappe.get_doc(lsa.DOCTYPE, f"LSA-{self.emp}-15")
		self.assertEqual((doc.status, doc.docstatus), ("Draft", 0))
		self.assertEqual(doc.milestone_date, getdate(add_days(today(), -1)))
		self.assertIn(doc.name, created)
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": self.hr_manager, "document_type": lsa.DOCTYPE}))

		self.assertEqual(lsa.create_awards(), [])  # again: none
		self.assertEqual(self.awards(), ["10", "15"])

	def test_job_on_the_milestone_day_and_not_before(self):
		frappe.db.set_value("Employee", self.emp, "date_of_joining", add_years(today(), -10))
		lsa.create_awards(add_days(today(), -1))
		self.assertEqual(self.awards(), [])
		lsa.create_awards()
		self.assertEqual(self.awards(), ["10"])

	def test_rejected_not_recreated_and_inactive_skipped(self):
		frappe.db.set_value("Employee", self.other, {"date_of_joining": add_years(today(), -20), "status": "Left"})
		lsa.create_awards()
		self.assertEqual(self.awards(self.other), [])  # not active

		self.act(self.hr_manager, f"LSA-{self.emp}-10", "Reject")
		self.assertEqual(lsa.create_awards(), [])

	# --- record rules ----------------------------------------------------------------------------

	def test_one_per_milestone_and_reached_only(self):
		lsa.create_awards()
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": lsa.DOCTYPE, "employee": self.emp, "milestone_years": "10"}).insert()
		with self.assertRaisesRegex(lsa.LongServiceAwardError, "reaches 20 years of service on"):
			frappe.get_doc({"doctype": lsa.DOCTYPE, "employee": self.emp, "milestone_years": "20"}).insert()

	# --- workflow --------------------------------------------------------------------------------

	def test_approve_and_award(self):
		lsa.create_awards()
		name = f"LSA-{self.emp}-15"
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.hr_user, name, "Approve")
		frappe.set_user(self.hr_manager)
		with self.assertRaisesRegex(lsa.LongServiceAwardError, "approved only with Approve"):
			frappe.get_doc(lsa.DOCTYPE, name).submit()
		frappe.set_user("Administrator")

		approved = self.act(self.hr_manager, name, "Approve")
		self.assertEqual((approved.status, approved.docstatus), ("Approved", 1))

		frappe.set_user(self.hr_user)
		doc = frappe.get_doc(lsa.DOCTYPE, name)
		doc.award_details = "Gold plaque"
		doc.save()
		frappe.set_user("Administrator")
		awarded = self.act(self.hr_user, name, "Mark Awarded")
		self.assertEqual((awarded.status, getdate(awarded.award_date), awarded.award_details), ("Awarded", getdate(today()), "Gold plaque"))

		cancelled = self.act(self.hr_manager, name, "Cancel")
		self.assertEqual((cancelled.status, cancelled.docstatus), ("Cancelled", 2))
