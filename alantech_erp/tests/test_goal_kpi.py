# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Goal as KPI: scorecard objective, target, weight and the "Goal Approval" workflow
(setup/goal_kpi.py, ClickUp 14yr2e58rx3).

Covered: objective / target / weight required (weight 0 < w <= 100) on a top-level goal; a
sub-goal needs a target, takes its parent's objective (also when the parent's changes) and has no
weight; Submit refused unless the employee's top-level, not archived goals in the cycle total
100%; the employee submits own goals only; the Reports To user gets the goal shared, a bell
notification, can comment and approve / reject; another employee cannot; HR Manager approves but
not their own goal; Reject -> edit -> Submit again; Submitted / Approved goals locked except for
HR Manager, progress still editable when Approved; HR Manager reopens an approved goal.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_goal_kpi

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup import balanced_scorecard, goal_kpi
from alantech_erp.tests.test_employee_notice_period import make_user


class UnitTestSetup(UnitTestCase):
	def test_hooks(self):
		events = frappe.get_hooks("doc_events").get("Goal", {})
		self.assertIn("alantech_erp.setup.goal_kpi.validate", events.get("validate", []))
		self.assertIn("alantech_erp.setup.goal_kpi.on_update", events.get("on_update", []))
		migrate = frappe.get_hooks("after_migrate")
		self.assertLess(
			migrate.index("alantech_erp.setup.balanced_scorecard.execute"),
			migrate.index("alantech_erp.setup.goal_kpi.execute"),
		)

	def test_transitions(self):
		actions = {(s, a, n) for s, a, n, *_ in goal_kpi.TRANSITIONS}
		self.assertIn(("Draft", "Submit", "Submitted"), actions)
		self.assertIn(("Submitted", "Approve", "Approved"), actions)
		self.assertIn(("Submitted", "Reject", "Rejected"), actions)
		self.assertIn(("Rejected", "Submit", "Submitted"), actions)


class IntegrationTestGoalKPI(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		employees = frappe.get_all(
			"Employee", filters={"status": "Active", "user_id": ("is", "not set")},
			fields=["name", "company"], limit=3, order_by="creation asc",
		)
		if len(employees) < 3:
			raise cls.skipTest(cls, "Need 3 active employees without a user")
		cls.emp, cls.mgr, cls.other = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("goal_kpi_test")
		self.addCleanup(frappe.db.rollback, save_point="goal_kpi_test")
		self.addCleanup(frappe.set_user, "Administrator")
		balanced_scorecard.execute()
		goal_kpi.execute()

		self.company = self.emp.company
		self.emp_user = make_user("_test-kpi-emp@example.com", ["Employee"], employee=self.emp.name)
		self.mgr_user = make_user("_test-kpi-mgr@example.com", ["Employee"], employee=self.mgr.name)
		self.other_user = make_user("_test-kpi-other@example.com", ["Employee"], employee=self.other.name)
		self.hr_user = make_user("_test-kpi-hrm@example.com", ["HR Manager", "Employee"])
		frappe.db.set_value("Employee", self.emp.name, "reports_to", self.mgr.name)
		# as on the site (ERPNext adds it when a user is linked): each employee sees only their own records
		from frappe.permissions import add_user_permission

		for employee, user in ((self.emp, self.emp_user), (self.mgr, self.mgr_user), (self.other, self.other_user)):
			add_user_permission("Employee", employee.name, user, ignore_permissions=True)

		self.cycle = frappe.get_doc({
			"doctype": "Appraisal Cycle",
			"cycle_name": f"_Test KPI Cycle {frappe.generate_hash(length=6)}",
			"company": self.company,
			"start_date": today(),
			"end_date": add_days(today(), 364),
			"kra_evaluation_method": "Manual Rating",
		}).insert(ignore_permissions=True).name
		scorecard = frappe.get_doc({
			"doctype": "Balanced Scorecard",
			"scorecard_name": self.cycle,
			"appraisal_cycle": self.cycle,
			"perspectives": [{"perspective": "Financial"}, {"perspective": "Customer"}],
			"objectives": [
				{"perspective": "Financial", "objective": "Grow revenue"},
				{"perspective": "Customer", "objective": "Improve satisfaction"},
			],
		}).insert(ignore_permissions=True)
		self.revenue, self.satisfaction = (r.scorecard_objective for r in scorecard.objectives)

	def goal(self, weight=100, **changes):
		doc = frappe.get_doc({
			"doctype": "Goal",
			"goal_name": f"_Test KPI {frappe.generate_hash(length=5)}",
			"employee": self.emp.name,
			"appraisal_cycle": self.cycle,
			"start_date": today(),
			"alt_scorecard_objective": self.revenue,
			"alt_target": "Revenue 5 M",
			"alt_weight": weight,
		})
		doc.update(changes)
		return doc

	def act(self, user, doc, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc("Goal", doc.name), action)
		finally:
			frappe.set_user("Administrator")

	# --- required fields -------------------------------------------------------------------------

	def test_objective_target_weight_required(self):
		for field, label in (("alt_scorecard_objective", "Scorecard Objective"), ("alt_target", "Target"),
							 ("alt_weight", "Weight %"), ("appraisal_cycle", "Appraisal Cycle")):
			doc = self.goal()
			doc.set(field, None)
			with self.assertRaisesRegex(goal_kpi.GoalKPIError, label):
				doc.insert(ignore_permissions=True, ignore_mandatory=True)  # the server rule, not the form

		for weight in (-5, 120):
			with self.assertRaisesRegex(goal_kpi.GoalKPIError, "more than 0 and at most 100"):
				self.goal(weight).insert(ignore_permissions=True)

		doc = self.goal(40).insert(ignore_permissions=True)
		self.assertEqual(doc.workflow_state, "Draft")

	def test_sub_goal(self):
		parent = self.goal(100, is_group=1).insert(ignore_permissions=True)
		child = self.goal(30, parent_goal=parent.name, alt_scorecard_objective=self.satisfaction)
		child.insert(ignore_permissions=True)
		self.assertEqual((child.alt_scorecard_objective, child.alt_weight), (self.revenue, 0))  # from the parent

		no_target = self.goal(parent_goal=parent.name, alt_target="")
		with self.assertRaisesRegex(goal_kpi.GoalKPIError, "Target"):
			no_target.insert(ignore_permissions=True, ignore_mandatory=True)

		parent.reload()
		parent.alt_scorecard_objective = self.satisfaction
		parent.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Goal", child.name, "alt_scorecard_objective"), self.satisfaction)
		# sub-goal weight does not count: total still 100
		self.assertEqual(goal_kpi.weight_total(self.emp.name, self.cycle), 100)

	# --- weights total 100% before Submit --------------------------------------------------------

	def test_submit_needs_weights_total_100(self):
		first = self.goal(60).insert(ignore_permissions=True)
		with self.assertRaisesRegex(goal_kpi.GoalWeightError, "add up to 60.0%"):
			self.act(self.emp_user, first, "Submit")

		second = self.goal(50, alt_scorecard_objective=self.satisfaction).insert(ignore_permissions=True)
		with self.assertRaisesRegex(goal_kpi.GoalWeightError, "add up to 110.0%"):
			self.act(self.emp_user, first, "Submit")

		second.alt_weight = 40
		second.save(ignore_permissions=True)
		self.assertEqual(self.act(self.emp_user, first, "Submit").workflow_state, "Submitted")
		self.assertEqual(self.act(self.emp_user, second, "Submit").workflow_state, "Submitted")

	def test_archived_goal_not_counted(self):
		goal = self.goal(100).insert(ignore_permissions=True)
		archived = self.goal(30).insert(ignore_permissions=True)
		frappe.db.set_value("Goal", archived.name, "status", "Archived")
		self.assertEqual(self.act(self.emp_user, goal, "Submit").workflow_state, "Submitted")

	def test_only_own_goal_submitted_by_employee(self):
		goal = self.goal().insert(ignore_permissions=True)
		frappe.share.add_docshare("Goal", goal.name, self.other_user, write=1, flags={"ignore_share_permission": 1})
		with self.assertRaises((WorkflowTransitionError, WorkflowPermissionError)):
			self.act(self.other_user, goal, "Submit")

	# --- manager approval ------------------------------------------------------------------------

	def test_manager_comments_and_approves(self):
		goal = self.goal().insert(ignore_permissions=True)
		frappe.set_user(self.mgr_user)
		self.assertFalse(frappe.has_permission("Goal", "read", goal.name))  # not before Submit
		frappe.set_user("Administrator")

		self.act(self.emp_user, goal, "Submit")
		self.assertTrue(frappe.db.exists(
			"Notification Log", {"for_user": self.mgr_user, "document_type": "Goal", "document_name": goal.name}
		))

		frappe.set_user(self.mgr_user)
		self.assertTrue(frappe.has_permission("Goal", "read", goal.name))
		frappe.get_doc("Goal", goal.name).add_comment("Comment", "Make the target quarterly.")
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists(
			"Comment", {"reference_doctype": "Goal", "reference_name": goal.name, "owner": self.mgr_user}
		))

		self.assertEqual(self.act(self.mgr_user, goal, "Approve").workflow_state, "Approved")
		self.assertTrue(frappe.db.exists(
			"Notification Log", {"for_user": self.emp_user, "document_type": "Goal", "document_name": goal.name}
		))

	def test_others_cannot_approve(self):
		goal = self.goal().insert(ignore_permissions=True)
		self.act(self.emp_user, goal, "Submit")
		for user in (self.emp_user, self.other_user):
			frappe.share.add_docshare("Goal", goal.name, user, write=1, flags={"ignore_share_permission": 1})
			with self.assertRaises((WorkflowTransitionError, WorkflowPermissionError)):
				self.act(user, goal, "Approve")

	def test_hr_manager_approves_but_not_own_goal(self):
		goal = self.goal().insert(ignore_permissions=True)
		self.act(self.emp_user, goal, "Submit")
		self.assertEqual(self.act(self.hr_user, goal, "Approve").workflow_state, "Approved")

		# the HR Manager's own goal
		frappe.db.set_value("Employee", self.other.name, "user_id", self.hr_user)
		own = self.goal(employee=self.other.name).insert(ignore_permissions=True)
		self.act(self.hr_user, own, "Submit")
		with self.assertRaises((WorkflowTransitionError, WorkflowPermissionError)):
			self.act(self.hr_user, own, "Approve")

	def test_reject_edit_resubmit(self):
		goal = self.goal().insert(ignore_permissions=True)
		self.act(self.emp_user, goal, "Submit")
		self.assertEqual(self.act(self.mgr_user, goal, "Reject").workflow_state, "Rejected")

		frappe.set_user(self.emp_user)
		doc = frappe.get_doc("Goal", goal.name)
		doc.alt_target = "Revenue 6 M"
		doc.save()
		frappe.set_user("Administrator")
		self.assertEqual(self.act(self.emp_user, goal, "Submit").workflow_state, "Submitted")

	# --- locking ---------------------------------------------------------------------------------

	def test_locked_after_submit(self):
		goal = self.goal().insert(ignore_permissions=True)
		self.act(self.emp_user, goal, "Submit")

		frappe.set_user(self.emp_user)
		doc = frappe.get_doc("Goal", goal.name)
		doc.alt_target = "Revenue 1 M"
		with self.assertRaisesRegex(frappe.PermissionError, "only HR Manager can change"):
			doc.save()
		frappe.set_user("Administrator")

		self.act(self.mgr_user, goal, "Approve")
		frappe.set_user(self.emp_user)
		doc = frappe.get_doc("Goal", goal.name)
		doc.alt_weight = 80
		with self.assertRaisesRegex(frappe.PermissionError, "Weight"):
			doc.save()
		doc.reload()
		doc.progress = 40  # progress stays editable
		doc.save()

		frappe.set_user(self.hr_user)
		doc = frappe.get_doc("Goal", goal.name)
		doc.alt_target = "Revenue 4 M"
		doc.save()
		frappe.set_user("Administrator")
		self.assertEqual(self.act(self.hr_user, goal, "Reopen").workflow_state, "Draft")
