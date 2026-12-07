# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Merit bonus: eligibility by rating and payment as Additional Salary (alantech/doctype/merit_bonus,
merit_bonus_rule, ClickUp 14yr2e58rx9).

Covered: rule checks (minimum rating, a % for every eligible rating, no % below the minimum,
duplicate rating, earning component); ranking of ratings; "Get Eligible Employees" lists only
finalised appraisals meeting the rule (also with "only if recommended"); Amount = Basic (Basic
component formula on the assignment base) x Bonus %; a hand-added ineligible row and a second
payment in the cycle are refused; workflow: HR User sends, HR Manager approves (not when on the
list), no submit around it; approval creates submitted Additional Salaries that the salary slip of
the payroll month picks up; cancelling cancels them; the letter renders.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_merit_bonus

Uses the set-up of test_year_end_appraisal. Nothing is kept: each test runs in a savepoint rolled back.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import UnitTestCase
from frappe.utils import getdate, today

from alantech_erp.alantech.doctype.merit_bonus import merit_bonus as mb
from alantech_erp.alantech.doctype.merit_bonus_rule.merit_bonus_rule import meets
from alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment import current_assignment
from alantech_erp.tests.test_employee_notice_period import make_user
from alantech_erp.tests.test_year_end_appraisal import YearEndCase

NOT_ALLOWED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestMeritBonus(UnitTestCase):
	def test_rating_order(self):
		self.assertTrue(meets("Outstanding", "Meets Expectations"))
		self.assertTrue(meets("Meets Expectations", "Meets Expectations"))
		self.assertFalse(meets("Needs Improvement", "Meets Expectations"))
		self.assertFalse(meets("", "Meets Expectations"))

	def test_setup(self):
		self.assertEqual(frappe.db.get_value("Salary Component", mb.COMPONENT, "type"), "Earning")
		self.assertTrue(frappe.db.exists("Print Format", "Merit Bonus Letter"))


class IntegrationTestMeritBonus(YearEndCase):
	needs_salary_assignment = True

	def setUp(self):
		super().setUp()
		mb.execute()
		self.hr_prep = make_user("_test-mb-hru@example.com", ["HR User"])
		# paid in this month's payroll (the test cycle lies years ahead, outside any fiscal year)
		self.payroll_date = getdate(today())
		assignment = current_assignment(self.emp.name, self.payroll_date)
		frappe.db.set_value("Salary Structure Assignment", assignment.name, "base", 20000)
		structure = frappe.db.get_value("Salary Structure Assignment", assignment.name, "salary_structure")
		self.expected_basic = mb.basic_amount(self.emp.name, "Basic", self.payroll_date)
		self.assertTrue(self.expected_basic, f"{structure} needs a Basic component")

		# final appraisal: KPI 3.6, competence 5 -> 4.02 Exceeds Expectations
		self.to_hr_review()
		self.act(self.hr_user, "Finalise")
		self.assertEqual(frappe.db.get_value("Appraisal", self.appraisal.name, "alt_overall_rating"), "Exceeds Expectations")

		self.rule = frappe.get_doc({
			"doctype": "Merit Bonus Rule",
			"appraisal_cycle": self.cycle.name,
			"minimum_rating": "Meets Expectations",
			"rates": [
				{"rating": "Outstanding", "bonus_percent": 20},
				{"rating": "Exceeds Expectations", "bonus_percent": 15},
				{"rating": "Meets Expectations", "bonus_percent": 10},
			],
		}).insert(ignore_permissions=True)

	def bonus(self, fill=True, **changes):
		doc = frappe.get_doc({"doctype": "Merit Bonus", "appraisal_cycle": self.cycle.name, "payroll_date": self.payroll_date})
		doc.update(changes)
		if fill:
			doc.fill_employees()
		return doc

	def act_on(self, user, doc, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc("Merit Bonus", doc.name), action)
		finally:
			frappe.set_user("Administrator")

	# --- rule ------------------------------------------------------------------------------------

	def test_rule_checks(self):
		cases = [
			({"minimum_rating": "Needs Improvement"}, "Add the Bonus % for"),
			({"rates": [{"rating": "Outstanding", "bonus_percent": 20}, {"rating": "Exceeds Expectations", "bonus_percent": 15},
				{"rating": "Meets Expectations", "bonus_percent": 10}, {"rating": "Unsatisfactory", "bonus_percent": 5}]}, "below the Minimum Rating"),
			({"rates": [{"rating": "Outstanding", "bonus_percent": 20}, {"rating": "Outstanding", "bonus_percent": 10}]}, "more than once"),
		]
		for changes, message in cases:
			doc = frappe.get_doc("Merit Bonus Rule", self.rule.name)
			doc.update(changes)
			with self.assertRaisesRegex(frappe.ValidationError, message):
				doc.save()
		deduction = frappe.db.get_value("Salary Component", {"type": "Deduction"}, "name")
		if deduction:
			doc = frappe.get_doc("Merit Bonus Rule", self.rule.name)
			doc.salary_component = deduction
			with self.assertRaisesRegex(frappe.ValidationError, "must be an Earning"):
				doc.save()

	# --- list ------------------------------------------------------------------------------------

	def test_eligible_employees_and_amount(self):
		doc = self.bonus()
		self.assertEqual([r.employee for r in doc.employees], [self.emp.name])
		row = doc.employees[0]
		self.assertEqual((row.appraisal, row.overall_rating, row.eligible), (self.appraisal.name, "Exceeds Expectations", 1))
		self.assertEqual((row.basic, row.bonus_percent), (self.expected_basic, 15))
		self.assertEqual(row.amount, round(self.expected_basic * 15 / 100, 2))
		doc.insert()
		self.assertEqual((doc.total_employees, doc.total_amount, doc.workflow_state), (1, row.amount, "Draft"))

	def test_not_eligible(self):
		frappe.db.set_value("Merit Bonus Rule", self.rule.name, "minimum_rating", "Outstanding")
		frappe.db.delete("Merit Bonus Rate", {"parent": self.rule.name, "rating": ("!=", "Outstanding")})
		self.assertEqual(self.bonus().employees, [])
		with self.assertRaisesRegex(mb.MeritBonusError, "is not eligible: Overall Rating Exceeds Expectations is below Outstanding"):
			self.bonus(fill=False, employees=[{"employee": self.emp.name}]).insert()

		frappe.db.set_value("Merit Bonus Rule", self.rule.name, {"minimum_rating": "Meets Expectations", "require_recommendation": 1})
		self.rule.reload()
		self.assertEqual(self.bonus().employees, [])  # recommended Retain, not Merit Bonus
		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Merit Bonus")
		self.assertEqual(len(self.bonus().employees), 1)

		with self.assertRaisesRegex(mb.MeritBonusError, "is not eligible: no finalised appraisal"):
			self.bonus(fill=False, employees=[{"employee": self.other.name}]).insert()

	def test_no_rule(self):
		frappe.delete_doc("Merit Bonus Rule", self.rule.name, force=1)
		with self.assertRaisesRegex(mb.MeritBonusError, "Create the Merit Bonus Rule"):
			self.bonus()

	# --- approval and payment --------------------------------------------------------------------

	def test_approval_pays_additional_salary(self):
		frappe.set_user(self.hr_prep)
		doc = self.bonus()
		doc.insert()
		frappe.set_user("Administrator")
		self.act_on(self.hr_prep, doc, "Submit for Approval")
		with self.assertRaises(NOT_ALLOWED):
			self.act_on(self.hr_prep, doc, "Approve")
		frappe.set_user(self.hr_user)
		with self.assertRaisesRegex(mb.MeritBonusError, "approved only with Approve"):
			frappe.get_doc("Merit Bonus", doc.name).submit()
		frappe.set_user("Administrator")

		approved = self.act_on(self.hr_user, doc, "Approve")
		self.assertEqual((approved.workflow_state, approved.docstatus), ("Approved", 1))
		additional = frappe.get_doc("Additional Salary", approved.employees[0].additional_salary)
		self.assertEqual(
			(additional.employee, additional.salary_component, additional.amount, additional.docstatus, str(additional.payroll_date)),
			(self.emp.name, "Merit Bonus", approved.employees[0].amount, 1, str(self.payroll_date)),
		)

		# the salary slip of the payroll month pays it
		from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

		structure = frappe.db.get_value("Salary Structure Assignment",
			current_assignment(self.emp.name, self.payroll_date).name, "salary_structure")
		slip = make_salary_slip(structure, employee=self.emp.name, posting_date=self.payroll_date)
		paid = [e.amount for e in slip.earnings if e.salary_component == "Merit Bonus"]
		self.assertEqual(paid, [approved.employees[0].amount])

		# paid once per cycle
		with self.assertRaisesRegex(mb.MeritBonusError, "already got a merit bonus"):
			self.bonus().insert()

		self.act_on(self.hr_user, doc, "Cancel")
		self.assertEqual(frappe.db.get_value("Additional Salary", additional.name, "docstatus"), 2)

	def test_hr_manager_on_list_cannot_approve(self):
		doc = self.bonus()
		doc.insert()
		self.act_on(self.hr_user, doc, "Submit for Approval")
		frappe.db.set_value("Employee", self.emp.name, "user_id", self.hr_user)
		with self.assertRaisesRegex(mb.MeritBonusError, "You are on this list"):
			self.act_on(self.hr_user, doc, "Approve")

	def test_reject_and_resend(self):
		doc = self.bonus()
		doc.insert()
		self.act_on(self.hr_user, doc, "Submit for Approval")
		self.assertEqual(self.act_on(self.hr_user, doc, "Reject").workflow_state, "Rejected")
		self.assertEqual(self.act_on(self.hr_user, doc, "Submit for Approval").workflow_state, "Pending Approval")

	def test_letter(self):
		doc = self.bonus()
		doc.insert()
		html = frappe.get_print("Merit Bonus", doc.name, print_format="Merit Bonus Letter")
		self.assertIn("Merit Bonus for", html)
		self.assertIn(doc.employees[0].employee_name, html)
