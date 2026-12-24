# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Year-end appraisal: self and manager ratings, overall score and rating (setup/year_end_appraisal.py,
ClickUp 14yr2e58rx6).

Covered: rating bands; KPI rows from approved top-level goals only (target, weight, objective);
the whole flow Self Appraisal -> Manager Review -> HR Review -> Finalised with the steps refused
while ratings are missing; who may give self / manager ratings and when; scores (KPI, competence,
self, Goal Score with the cycle's competence weight, Final Score without and with a cycle formula
using kpi_score, Overall Rating); not final without HR Review; Return to Employee / Manager; the
manager gets the appraisal shared and notified.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_year_end_appraisal

Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup import appraisal_competence, balanced_scorecard, goal_kpi
from alantech_erp.setup import year_end_appraisal as ye
from alantech_erp.tests.test_employee_notice_period import make_user

NOT_ALLOWED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestYearEnd(UnitTestCase):
	def test_rating_bands(self):
		self.assertEqual(
			[ye.overall_rating(s) for s in (0, 1, 1.5, 2.49, 2.5, 3.6, 4.5, 5)],
			["", "Unsatisfactory", "Needs Improvement", "Needs Improvement", "Meets Expectations",
			 "Exceeds Expectations", "Outstanding", "Outstanding"],
		)

	def test_weighted(self):
		rows = [frappe._dict(manager_rating=4, weight=60), frappe._dict(manager_rating=3, weight=40)]
		self.assertEqual(ye.weighted(rows, "manager_rating"), 3.6)

	def test_hooks(self):
		self.assertEqual(
			frappe.get_hooks("override_doctype_class")["Appraisal"][-1], "alantech_erp.setup.year_end_appraisal.AlantechAppraisal"
		)
		migrate = frappe.get_hooks("after_migrate")
		self.assertLess(
			migrate.index("alantech_erp.setup.appraisal_competence.execute"),
			migrate.index("alantech_erp.setup.year_end_appraisal.execute"),
		)


class YearEndCase(IntegrationTestCase):
	"""Set-up shared with test_appraisal_recommendation: employee, manager, other employee, HR Manager,
	a cycle with a scorecard, two approved goals (60 / 40) and a draft one, a competence, an Appraisal."""

	# subclasses may ask for an appraisee with a submitted Salary Structure Assignment / a banded grade
	needs_salary_assignment = False

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		appraised = frappe.get_all("Appraisal", pluck="employee")
		employees = frappe.get_all(
			"Employee",
			filters={"status": "Active", "user_id": ("is", "not set"), "name": ("not in", appraised or [""])},
			fields=["name", "company"], limit=3, order_by="creation asc",
		)
		if cls.needs_salary_assignment:
			paid = set(frappe.get_all("Salary Structure Assignment", filters={"docstatus": 1}, pluck="employee"))
			employees.sort(key=lambda e: e.name not in paid)  # the appraisee first
			if employees and employees[0].name not in paid:
				raise cls.skipTest(cls, "Need an employee with a submitted Salary Structure Assignment")
			cls.grade = frappe.db.get_value("Employee Grade", {"alt_min_gross": (">", 0), "alt_max_gross": (">", 0)}, "name")
		else:
			cls.grade = frappe.db.get_value("Employee Grade", {}, "name")
		if len(employees) < 3 or not cls.grade:
			raise cls.skipTest(cls, "Need 3 active employees without user / appraisal and an Employee Grade")
		cls.emp, cls.mgr, cls.other = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("year_end_test")
		self.addCleanup(frappe.db.rollback, save_point="year_end_test")
		self.addCleanup(frappe.set_user, "Administrator")
		for setup in (balanced_scorecard, goal_kpi, appraisal_competence, ye):
			setup.execute()

		self.emp_user = make_user("_test-ye-emp@example.com", ["Employee"], employee=self.emp.name)
		self.mgr_user = make_user("_test-ye-mgr@example.com", ["Employee"], employee=self.mgr.name)
		self.other_user = make_user("_test-ye-other@example.com", ["Employee"], employee=self.other.name)
		self.hr_user = make_user("_test-ye-hrm@example.com", ["HR Manager", "HR User", "Employee"])
		frappe.db.set_value("Employee", self.emp.name, {"reports_to": self.mgr.name, "grade": self.grade})
		for employee, user in ((self.emp, self.emp_user), (self.mgr, self.mgr_user), (self.other, self.other_user)):
			add_user_permission("Employee", employee.name, user, ignore_permissions=True)

		start = add_days(today(), 800)  # clear of the site's appraisals
		self.cycle = frappe.get_doc({
			"doctype": "Appraisal Cycle",
			"cycle_name": f"_Test YE Cycle {frappe.generate_hash(length=6)}",
			"company": self.emp.company,
			"start_date": start,
			"end_date": add_days(start, 364),
			"kra_evaluation_method": "Automated Based on Goal Progress",
		}).insert(ignore_permissions=True)

		scorecard = frappe.get_doc({
			"doctype": "Balanced Scorecard",
			"scorecard_name": self.cycle.name,
			"appraisal_cycle": self.cycle.name,
			"perspectives": [{"perspective": "Financial"}, {"perspective": "Customer"}],
			"objectives": [
				{"perspective": "Financial", "objective": "Grow revenue"},
				{"perspective": "Customer", "objective": "Improve satisfaction"},
			],
		}).insert(ignore_permissions=True)
		revenue, satisfaction = (r.scorecard_objective for r in scorecard.objectives)
		self.goals = [
			self.goal("Revenue", revenue, "Revenue 5 M", 60, "Approved"),
			self.goal("Satisfaction", satisfaction, "CSAT 90%", 40, "Approved"),
			self.goal("Draft one", satisfaction, "x", 10, "Draft"),  # not approved: not rated
		]

		competence = frappe.get_doc({
			"doctype": "Competence",
			"competence_name": f"_Test YE Teamwork {frappe.generate_hash(length=4)}",
			"grade_levels": [{"grade": self.grade, "expected_level": 3}],
		}).insert(ignore_permissions=True)

		self.appraisal = frappe.get_doc({
			"doctype": "Appraisal",
			"employee": self.emp.name,
			"appraisal_cycle": self.cycle.name,
			"alt_competences": [{"competence": competence.name, "target_score": 4, "weight": 100}],
		}).insert(ignore_permissions=True)

	def goal(self, name, objective, target, weight, state):
		goal = frappe.get_doc({
			"doctype": "Goal",
			"goal_name": name,
			"employee": self.emp.name,
			"appraisal_cycle": self.cycle.name,
			"start_date": self.cycle.start_date,
			"alt_scorecard_objective": objective,
			"alt_target": target,
			"alt_weight": weight,
		}).insert(ignore_permissions=True)
		frappe.db.set_value("Goal", goal.name, "workflow_state", state)
		return goal.name

	def edit(self, user, ratings, field):
		"""ratings: KPI ratings in goal order + the competence rating last."""
		frappe.set_user(user)
		try:
			doc = frappe.get_doc("Appraisal", self.appraisal.name)
			for row, rating in zip([*doc.alt_kpis, *doc.alt_competences], ratings):
				row.set(field, rating)
			if field == "manager_rating" and user != self.emp_user:
				# required to Send to HR (ClickUp 14yr2e58rx7)
				doc.alt_recommendation = "Retain"
				doc.alt_recommendation_effective_date = self.cycle.end_date
			doc.save()
			return doc
		finally:
			frappe.set_user("Administrator")

	def act(self, user, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc("Appraisal", self.appraisal.name), action)
		finally:
			frappe.set_user("Administrator")

	def to_manager_review(self):
		self.edit(self.emp_user, [3, 4, 4], "self_rating")
		self.act(self.emp_user, "Submit Self Appraisal")

	def to_hr_review(self):
		self.to_manager_review()
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")
		self.act(self.mgr_user, "Send to HR")


class IntegrationTestYearEnd(YearEndCase):
	# --- KPI rows --------------------------------------------------------------------------------

	def test_kpi_rows_from_approved_goals(self):
		self.assertEqual(self.appraisal.workflow_state, ye.SELF)
		rows = [(r.goal, r.target, r.weight) for r in self.appraisal.alt_kpis]
		self.assertEqual(rows, [(self.goals[0], "Revenue 5 M", 60), (self.goals[1], "CSAT 90%", 40)])

	# --- the flow --------------------------------------------------------------------------------

	def test_full_flow_scores_and_rating(self):
		# self appraisal: refused until every self rating is given
		self.edit(self.emp_user, [3, 4], "self_rating")
		with self.assertRaisesRegex(ye.AppraisalRatingError, "Give every self rating"):
			self.act(self.emp_user, "Submit Self Appraisal")
		self.to_manager_review()

		doc = frappe.get_doc("Appraisal", self.appraisal.name)
		self.assertEqual((doc.alt_self_kpi_score, doc.alt_self_competence_score), (3.4, 4))

		# the manager: shared, notified; refused until every manager rating is given
		frappe.set_user(self.mgr_user)
		self.assertTrue(frappe.has_permission("Appraisal", "read", self.appraisal.name))
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": self.mgr_user, "document_name": self.appraisal.name}))
		self.edit(self.mgr_user, [4, 3], "manager_rating")
		with self.assertRaisesRegex(ye.AppraisalRatingError, "Give every manager rating"):
			self.act(self.mgr_user, "Send to HR")
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")

		doc = frappe.get_doc("Appraisal", self.appraisal.name)
		# KPI 4 x 60% + 3 x 40% = 3.6; competence 5; Goal Score 3.6 x 70% + 5 x 30% = 4.02
		self.assertEqual((doc.alt_kpi_score, doc.alt_competence_score, doc.total_score), (3.6, 5, 4.02))
		self.assertEqual((doc.final_score, doc.alt_overall_rating), (4.02, "Exceeds Expectations"))

		self.act(self.mgr_user, "Send to HR")
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.mgr_user, "Finalise")
		final = self.act(self.hr_user, "Finalise")
		self.assertEqual((final.workflow_state, final.docstatus), (ye.FINAL, 1))
		self.assertEqual(final.alt_hr_reviewed_by, self.hr_user)
		self.assertTrue(final.alt_hr_reviewed_on)

	def test_not_final_without_hr_review(self):
		for action in ("Finalise", "Send to HR"):
			with self.assertRaises(NOT_ALLOWED):
				self.act(self.hr_user, action)  # from Self Appraisal
		self.to_manager_review()
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.hr_user, "Finalise")  # from Manager Review
		frappe.set_user(self.hr_user)
		doc = frappe.get_doc("Appraisal", self.appraisal.name)
		with self.assertRaises(frappe.ValidationError):
			doc.submit()  # no direct submit around the workflow

	def test_who_rates_when(self):
		# manager ratings not in Self Appraisal, self ratings only by the appraisee
		with self.assertRaisesRegex(frappe.PermissionError, "Manager ratings are given"):
			self.edit(self.hr_user, [4], "manager_rating")
		self.to_manager_review()
		with self.assertRaisesRegex(frappe.PermissionError, "Self ratings are given"):
			self.edit(self.emp_user, [5], "self_rating")  # after submitting the self appraisal
		with self.assertRaisesRegex(frappe.PermissionError, "Manager ratings are given"):
			self.edit(self.emp_user, [5], "manager_rating")  # the appraisee
		with self.assertRaisesRegex(ye.AppraisalRatingError, "must be from 1 to 5"):
			self.edit(self.mgr_user, [6], "manager_rating")

	def test_returns(self):
		self.to_manager_review()
		self.assertEqual(self.act(self.mgr_user, "Return to Employee").workflow_state, ye.SELF)
		self.edit(self.emp_user, [4], "self_rating")  # can change again
		self.act(self.emp_user, "Submit Self Appraisal")
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")
		self.act(self.mgr_user, "Send to HR")
		self.assertEqual(self.act(self.hr_user, "Return to Manager").workflow_state, ye.MANAGER)

	def test_who_is_notified(self):
		def told(user):
			return frappe.db.exists("Notification Log", {"for_user": user, "document_name": self.appraisal.name})

		self.to_manager_review()
		self.assertTrue(told(self.mgr_user))  # the Reports To user, without any HR role
		self.assertFalse(told(self.other_user))
		self.assertFalse(told(self.hr_user))

	def test_no_reporting_manager(self):
		frappe.db.set_value("Employee", self.emp.name, "reports_to", None)
		self.to_manager_review()
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": self.hr_user, "document_name": self.appraisal.name}))
		self.edit(self.hr_user, [4, 3, 5], "manager_rating")
		self.assertEqual(self.act(self.hr_user, "Send to HR").workflow_state, ye.HR_REVIEW)

	def test_others_cannot_review(self):
		self.to_manager_review()
		frappe.share.add_docshare("Appraisal", self.appraisal.name, self.other_user, write=1,
			flags={"ignore_share_permission": 1})
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.other_user, "Send to HR")
		with self.assertRaises(NOT_ALLOWED):
			self.act(self.emp_user, "Send to HR")

	# --- formula ---------------------------------------------------------------------------------

	def test_cycle_formula_and_competence_weight(self):
		self.to_manager_review()
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")

		frappe.db.set_value("Appraisal Cycle", self.cycle.name, "alt_competence_weight", 50)
		doc = frappe.get_doc("Appraisal", self.appraisal.name)
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.total_score, 4.3)  # 3.6 x 50% + 5 x 50%

		frappe.db.set_value("Appraisal Cycle", self.cycle.name, {
			"calculate_final_score_based_on_formula": 1, "final_score_formula": "kpi_score * 0.5 + competence_score * 0.5 - 1",
		})
		frappe.clear_document_cache("Appraisal Cycle", self.cycle.name)
		doc.save(ignore_permissions=True)
		self.assertEqual((doc.final_score, doc.alt_overall_rating), (3.3, "Meets Expectations"))
