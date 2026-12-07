# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Development Plan / ICDP (alantech/doctype/development_plan, ClickUp 14yr2e58rx5).

Covered: skill gaps from the Designation skills and the Employee Skill Map (below 3 stars, weakest
first, current level on the rows); rules (one plan per employee and cycle, at least one activity,
no cancelled training event, training event only on Training rows); the workflow: the employee
submits their own plan only, the Reports To user gets it shared and notified and approves /
rejects, others cannot, HR Manager approves but not their own plan, Reject -> edit -> Submit; on
approval: attendee + Employee Training row for an existing event, a Draft Training Event request
(with HR Manager notification) when there is none, nothing for other activity types; activity
status editable after approval; HR Manager cancels.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_development_plan

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.alantech.doctype.development_plan import development_plan as dp
from alantech_erp.tests.test_employee_notice_period import make_user

NOT_ALLOWED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestDevelopmentPlan(UnitTestCase):
	def test_stars(self):
		self.assertEqual([dp.stars(v) for v in (0, 0.2, 0.6, 1, 4)], [0, 1, 3, 5, 4])

	def test_hooks(self):
		self.assertIn(
			"alantech_erp.alantech.doctype.development_plan.development_plan.execute", frappe.get_hooks("after_migrate")
		)


class IntegrationTestDevelopmentPlan(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		employees = frappe.get_all(
			"Employee", filters={"status": "Active", "user_id": ("is", "not set"), "designation": ("is", "set")},
			fields=["name", "company", "designation"], limit=3, order_by="creation asc",
		)
		if len(employees) < 3:
			raise cls.skipTest(cls, "Need 3 active employees with a designation and no user")
		cls.emp, cls.mgr, cls.other = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("icdp_test")
		self.addCleanup(frappe.db.rollback, save_point="icdp_test")
		self.addCleanup(frappe.set_user, "Administrator")
		dp.execute()

		self.emp_user = make_user("_test-icdp-emp@example.com", ["Employee"], employee=self.emp.name)
		self.mgr_user = make_user("_test-icdp-mgr@example.com", ["Employee"], employee=self.mgr.name)
		self.other_user = make_user("_test-icdp-other@example.com", ["Employee"], employee=self.other.name)
		self.hr_user = make_user("_test-icdp-hrm@example.com", ["HR Manager", "Employee"])
		frappe.db.set_value("Employee", self.emp.name, "reports_to", self.mgr.name)
		for employee, user in ((self.emp, self.emp_user), (self.mgr, self.mgr_user), (self.other, self.other_user)):
			add_user_permission("Employee", employee.name, user, ignore_permissions=True)

		self.cycle = frappe.get_doc({
			"doctype": "Appraisal Cycle",
			"cycle_name": f"_Test ICDP Cycle {frappe.generate_hash(length=6)}",
			"company": self.emp.company,
			"start_date": today(),
			"end_date": add_days(today(), 364),
			"kra_evaluation_method": "Manual Rating",
		}).insert(ignore_permissions=True).name

		for skill in ("_Test Excel", "_Test Negotiation", "_Test Safety", "_Test Python"):
			if not frappe.db.exists("Skill", skill):
				frappe.get_doc({"doctype": "Skill", "skill_name": skill}).insert(ignore_permissions=True)
		designation = frappe.get_doc("Designation", self.emp.designation)
		designation.set("skills", [{"skill": "_Test Excel"}, {"skill": "_Test Negotiation"}, {"skill": "_Test Safety"}])
		designation.save(ignore_permissions=True)
		frappe.db.delete("Employee Skill Map", {"employee": self.emp.name})
		frappe.get_doc({
			"doctype": "Employee Skill Map",
			"employee": self.emp.name,
			"employee_skills": [
				{"skill": "_Test Excel", "proficiency": 0.8},  # 4 stars: no gap
				{"skill": "_Test Negotiation", "proficiency": 0.4},  # 2 stars
				{"skill": "_Test Python", "proficiency": 0.2},  # 1 star, not a designation skill
			],
		}).insert(ignore_permissions=True)

		self.event = frappe.get_doc({
			"doctype": "Training Event",
			"event_name": f"_Test Negotiation Workshop {frappe.generate_hash(length=5)}",
			"event_status": "Scheduled",
			"type": "Workshop",
			"company": self.emp.company,
			"location": "Head Office",
			"start_time": f"{add_days(today(), 30)} 09:00:00",
			"end_time": f"{add_days(today(), 30)} 17:00:00",
			"introduction": "Negotiation basics",
		}).insert(ignore_permissions=True)
		self.event.submit()

	def plan(self, **changes):
		doc = frappe.get_doc({
			"doctype": "Development Plan",
			"employee": self.emp.name,
			"appraisal_cycle": self.cycle,
			"activities": [
				{"skill": "_Test Negotiation", "activity_type": "Training", "action": "Attend the workshop",
				 "training_event": self.event.name, "due_date": add_days(today(), 30)},
				{"skill": "_Test Safety", "activity_type": "Training", "action": "Safety course",
				 "due_date": add_days(today(), 60)},
				{"skill": "_Test Python", "activity_type": "Mentoring", "action": "Pair with a senior",
				 "due_date": add_days(today(), 90)},
			],
		})
		doc.update(changes)
		return doc

	def act(self, user, doc, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc("Development Plan", doc.name), action)
		finally:
			frappe.set_user("Administrator")

	def submitted_plan(self):
		frappe.set_user(self.emp_user)
		doc = self.plan().insert()
		frappe.set_user("Administrator")
		self.act(self.emp_user, doc, "Submit")
		return doc

	# --- skill gaps ------------------------------------------------------------------------------

	def test_skill_gaps(self):
		frappe.set_user(self.emp_user)
		gaps = dp.get_skill_gaps(self.emp.name)
		self.assertEqual(
			[(g["skill"], g["current_level"]) for g in gaps],
			[("_Test Safety", 0), ("_Test Python", 1), ("_Test Negotiation", 2)],
		)
		frappe.set_user(self.mgr_user)
		self.assertEqual(len(dp.get_skill_gaps(self.emp.name)), 3)
		frappe.set_user(self.other_user)
		with self.assertRaises(frappe.PermissionError):
			dp.get_skill_gaps(self.emp.name)

	# --- rules -----------------------------------------------------------------------------------

	def test_employee_drafts_plan(self):
		frappe.set_user(self.emp_user)
		doc = self.plan().insert()
		self.assertEqual(doc.workflow_state, "Draft")
		self.assertEqual(doc.approver, self.mgr_user)
		self.assertEqual([r.current_level for r in doc.activities], [2, 0, 1])

	def test_rules(self):
		self.plan().insert(ignore_permissions=True)
		with self.assertRaisesRegex(dp.DevelopmentPlanError, "already has development plan"):
			self.plan().insert(ignore_permissions=True)

		frappe.db.delete("Development Plan", {"employee": self.emp.name})
		with self.assertRaisesRegex(frappe.ValidationError, "at least one development activity"):
			self.plan(activities=[]).insert(ignore_permissions=True)

		frappe.db.set_value("Training Event", self.event.name, "event_status", "Cancelled")
		with self.assertRaisesRegex(dp.DevelopmentPlanError, "is cancelled"):
			self.plan().insert(ignore_permissions=True)

		frappe.db.set_value("Training Event", self.event.name, "event_status", "Scheduled")
		doc = self.plan()
		doc.activities[2].training_event = self.event.name  # Mentoring row
		doc.insert(ignore_permissions=True)
		self.assertIsNone(doc.activities[2].training_event)

	# --- workflow --------------------------------------------------------------------------------

	def test_only_own_plan_submitted_by_employee(self):
		doc = self.plan().insert(ignore_permissions=True)
		frappe.share.add_docshare("Development Plan", doc.name, self.other_user, write=1, submit=1,
			flags={"ignore_share_permission": 1})
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.other_user, doc, "Submit")

	def test_manager_approves_and_training_records_created(self):
		doc = self.submitted_plan()
		self.assertTrue(frappe.db.exists(
			"Notification Log", {"for_user": self.mgr_user, "document_type": "Development Plan", "document_name": doc.name}
		))
		frappe.set_user(self.mgr_user)
		self.assertTrue(frappe.has_permission("Development Plan", "read", doc.name))
		frappe.set_user("Administrator")

		approved = self.act(self.mgr_user, doc, "Approve")
		self.assertEqual((approved.workflow_state, approved.docstatus), ("Approved", 1))
		rows = frappe.get_all("Development Plan Activity", filters={"parent": doc.name},
			fields=["skill", "training_event", "training_result"], order_by="idx")

		# existing event: attendee + Employee Training
		self.assertEqual((rows[0].training_event, rows[0].training_result), (self.event.name, dp.ADDED))
		self.assertTrue(frappe.db.exists("Training Event Employee", {"parent": self.event.name, "employee": self.emp.name}))
		self.assertTrue(frappe.db.exists("Employee Training", {"parent": self.emp.name, "training": self.event.name}))

		# no event: a Draft Training Event request with the employee
		request = rows[1].training_event
		self.assertEqual(rows[1].training_result, dp.REQUESTED)
		self.assertEqual(frappe.db.get_value("Training Event", request, "docstatus"), 0)
		self.assertTrue(frappe.db.exists("Training Event Employee", {"parent": request, "employee": self.emp.name}))
		self.assertTrue(frappe.db.exists(
			"Notification Log", {"for_user": self.hr_user, "document_type": "Development Plan", "document_name": doc.name}
		))

		# mentoring: nothing
		self.assertFalse(rows[2].training_event or rows[2].training_result)
		self.assertTrue(frappe.db.exists(
			"Notification Log",
			{"for_user": self.emp_user, "document_name": doc.name, "subject": ("like", "%approved%")},
		))

	def test_status_editable_after_approval(self):
		doc = self.submitted_plan()
		self.act(self.mgr_user, doc, "Approve")
		frappe.set_user(self.emp_user)
		plan = frappe.get_doc("Development Plan", doc.name)
		plan.activities[2].status = "Completed"
		plan.save()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Development Plan Activity", plan.activities[2].name, "status"), "Completed")
		self.assertEqual(self.act(self.hr_user, doc, "Cancel").docstatus, 2)

	def test_no_direct_submit(self):
		frappe.set_user(self.emp_user)
		doc = self.plan().insert()
		with self.assertRaisesRegex(dp.DevelopmentPlanError, "approved only with Approve"):
			doc.submit()
		frappe.set_user("Administrator")

		self.act(self.emp_user, doc, "Submit")
		frappe.set_user(self.hr_user)
		with self.assertRaisesRegex(dp.DevelopmentPlanError, "approved only with Approve"):
			frappe.get_doc("Development Plan", doc.name).submit()  # Submitted, not Approved
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("Training Event Employee", {"parent": self.event.name, "employee": self.emp.name}))

	def test_others_cannot_approve(self):
		doc = self.submitted_plan()
		for user in (self.emp_user, self.other_user):
			frappe.share.add_docshare("Development Plan", doc.name, user, write=1, submit=1,
				flags={"ignore_share_permission": 1})
			with self.assertRaises(NOT_ALLOWED):
				self.act(user, doc, "Approve")

	def test_hr_manager_approves_but_not_own_plan(self):
		doc = self.submitted_plan()
		self.assertEqual(self.act(self.hr_user, doc, "Approve").workflow_state, "Approved")

		frappe.db.set_value("Employee", self.other.name, "user_id", self.hr_user)
		own = self.plan(employee=self.other.name).insert(ignore_permissions=True)
		self.act(self.hr_user, own, "Submit")
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.hr_user, own, "Approve")

	def test_reject_edit_resubmit(self):
		doc = self.submitted_plan()
		self.assertEqual(self.act(self.mgr_user, doc, "Reject").workflow_state, "Rejected")
		self.assertFalse(frappe.db.exists("Training Event Employee", {"parent": self.event.name, "employee": self.emp.name}))

		frappe.set_user(self.emp_user)
		plan = frappe.get_doc("Development Plan", doc.name)
		plan.activities[1].action = "Safety course with certificate"
		plan.save()
		frappe.set_user("Administrator")
		self.assertEqual(self.act(self.emp_user, doc, "Submit").workflow_state, "Submitted")
