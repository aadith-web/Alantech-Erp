# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Uniform deduction on resignation within the set years (ClickUp 14yr2e58xa2).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_uniform_deduction

Unit: the settings fields, the doctype, the amount rule.
Integration, with an active employee who has a Salary Structure Assignment and no salary slip this
month (skipped when there is none): a resignation within the period raises a Pending Confirmation
deduction and notifies HR Managers; Confirm creates one submitted Additional Salary ("Uniform
Deduction" Deduction); Skip creates none; uniforms outside the period, period 0 and no uniforms raise
nothing; withdrawing the resignation cancels the deduction and its Additional Salary; HR User cannot
confirm. ClickUp 14yr2e595ga: an employee who left a year ago, whose final salary slip is processed,
is still deducted (Additional Salary on the next unprocessed payroll date, after the Relieving Date).
Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, add_years, flt, get_first_day, nowdate

from alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction import (
	COMPONENT,
	CONFIRMED,
	FIXED,
	FULL_VALUE,
	PENDING,
	SKIPPED,
	CANCELLED,
	UniformDeductionError,
	deduction_amount,
)

DOCTYPE = "Uniform Deduction"
SETTINGS = "Uniform Issue Settings"


class UnitTestUniformDeduction(UnitTestCase):
	def test_settings_fields(self):
		meta = frappe.get_meta(SETTINGS)
		self.assertEqual(meta.get_field("uniform_deduction_period").fieldtype, "Int")
		self.assertEqual(meta.get_field("uniform_deduction_rule").options.split("\n"), [FULL_VALUE, FIXED])
		self.assertEqual(meta.get_field("uniform_deduction_fixed_amount").fieldtype, "Currency")

	def test_doctype(self):
		meta = frappe.get_meta(DOCTYPE)
		self.assertFalse(meta.is_submittable)
		self.assertEqual(meta.get_field("status").options.split("\n"), [PENDING, CONFIRMED, SKIPPED, CANCELLED])
		perms = {p.role: p for p in meta.permissions}
		self.assertTrue(perms["HR Manager"].write)
		self.assertFalse(perms["HR User"].write)

	def test_amount_rule(self):
		uniforms = [frappe._dict(total_amount=1200), frappe._dict(total_amount=800)]
		self.assertEqual(deduction_amount(frappe._dict(rule=FULL_VALUE, fixed_amount=500), uniforms), (2000, 2000))
		self.assertEqual(deduction_amount(frappe._dict(rule=FIXED, fixed_amount=500), uniforms), (2000, 500))


class IntegrationTestUniformDeduction(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		with_salary = frappe.get_all("Salary Structure Assignment",
			filters={"docstatus": 1, "from_date": ["<=", get_first_day(nowdate())]}, pluck="employee")
		employees = frappe.get_all("Employee", filters={"status": "Active", "name": ["in", with_salary or [""]],
			"relieving_date": ["is", "not set"], "resignation_letter_date": ["is", "not set"]}, pluck="name", order_by="creation")
		employees = [e for e in employees if not frappe.db.exists("Salary Slip", {"employee": e, "docstatus": 1,
			"end_date": [">=", nowdate()]}) and not frappe.db.exists(DOCTYPE, {"employee": e})]
		if not employees:
			raise cls.skipTest(cls, "Need an active employee with a Salary Structure Assignment and no slip this month")
		cls.employee = employees[0]

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("uniform_deduction")
		self.addCleanup(frappe.db.rollback, save_point="uniform_deduction")
		self.addCleanup(frappe.clear_document_cache, SETTINGS, SETTINGS)
		self.settings(years=1)

	def settings(self, years, rule=FULL_VALUE, fixed=0):
		frappe.db.set_single_value(SETTINGS, {"uniform_deduction_period": years, "uniform_deduction_rule": rule,
			"uniform_deduction_fixed_amount": fixed})
		frappe.clear_document_cache(SETTINGS, SETTINGS)

	def uniform(self, issue_date, amount):
		"""A submitted uniform issue (stock is not part of this rule, so it is written directly)."""
		emp = frappe.db.get_value("Employee", self.employee, ["company", "employee_name"], as_dict=True)
		doc = frappe.get_doc({"doctype": "Employee Uniform Issue", "naming_series": "EUI-.YYYY.-.#####",
			"employee": self.employee, "employee_name": emp.employee_name, "company": emp.company,
			"issue_date": issue_date, "total_qty": 2, "total_amount": amount, "docstatus": 1})
		doc.set_new_name()
		doc.db_insert()
		return doc.name

	def resign(self, resignation_date=None, relieving_date=None):
		emp = frappe.get_doc("Employee", self.employee)
		emp.resignation_letter_date = resignation_date
		emp.relieving_date = relieving_date
		emp.flags.ignore_mandatory = True
		emp.save(ignore_permissions=True)
		return emp

	def request(self):
		name = frappe.db.get_value(DOCTYPE, {"employee": self.employee}, "name", order_by="creation desc")
		return frappe.get_doc(DOCTYPE, name) if name else None

	def resign_today(self):
		return self.resign(nowdate(), add_days(nowdate(), 20))

	def test_within_period_pending_and_notified(self):
		recent = self.uniform(add_days(nowdate(), -100), 1500)
		self.uniform(add_years(nowdate(), -2), 900)  # outside the 1 year period
		self.resign_today()
		request = self.request()
		self.assertEqual(request.status, PENDING)
		self.assertEqual([r.employee_uniform_issue for r in request.items], [recent])
		self.assertEqual(flt(request.deduction_amount), 1500)
		self.assertFalse(request.additional_salary)
		self.assertTrue(frappe.db.exists("Notification Log", {"document_type": DOCTYPE, "document_name": request.name}))

	def test_confirm_creates_additional_salary(self):
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		request = self.request()
		request.confirm(deduction_amount=1000)
		request.reload()
		self.assertEqual(request.status, CONFIRMED)
		salary = frappe.get_doc("Additional Salary", request.additional_salary)
		self.assertEqual((salary.docstatus, salary.salary_component, flt(salary.amount)), (1, COMPONENT, 1000))
		self.assertEqual(frappe.db.get_value("Salary Component", COMPONENT, "type"), "Deduction")
		self.assertEqual((salary.ref_doctype, salary.ref_docname), (DOCTYPE, request.name))
		with self.assertRaises(UniformDeductionError):
			request.confirm()  # only once
		# withdrawing the resignation cancels it
		self.resign(None, None)
		request.reload()
		self.assertEqual(request.status, CANCELLED)
		self.assertEqual(frappe.db.get_value("Additional Salary", salary.name, "docstatus"), 2)

	def test_skip_creates_nothing(self):
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		request = self.request()
		request.skip()
		request.reload()
		self.assertEqual(request.status, SKIPPED)
		self.assertFalse(request.additional_salary)
		self.assertFalse(frappe.db.exists("Additional Salary", {"ref_doctype": DOCTYPE, "ref_docname": request.name}))
		# a later date change keeps HR's decision
		self.resign(add_days(nowdate(), 1), add_days(nowdate(), 20))
		self.assertEqual(self.request().status, SKIPPED)

	def test_fixed_amount_rule(self):
		self.settings(years=1, rule=FIXED, fixed=500)
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		self.assertEqual(flt(self.request().deduction_amount), 500)

	def test_nothing_raised(self):
		self.uniform(add_years(nowdate(), -2), 900)  # outside the period
		self.resign_today()
		self.assertIsNone(self.request())
		self.settings(years=0)  # turned off
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign(add_days(nowdate(), 1), add_days(nowdate(), 20))
		self.assertIsNone(self.request())

	def test_status_only_by_confirm_or_skip(self):
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		request = self.request()
		request.status = CONFIRMED
		with self.assertRaises(UniformDeductionError):
			request.save()

	def test_hr_user_cannot_confirm(self):
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		request = self.request()
		user = frappe.db.get_value("Has Role", {"role": "HR User", "parenttype": "User",
			"parent": ["not in", ["Administrator"]]}, "parent")
		if not user or {"HR Manager", "System Manager"} & set(frappe.get_roles(user)):
			self.skipTest("no HR User without HR Manager on this site")
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			request.confirm()

	def test_withdraw_blocked_once_deducted(self):
		self.uniform(add_days(nowdate(), -30), 1200)
		self.resign_today()
		request = self.request()
		request.confirm()
		request.reload()
		# a submitted salary slip deducted it (row written directly: no payroll run in a test)
		row = frappe.get_doc({"doctype": "Salary Detail", "parenttype": "Salary Slip", "parentfield": "deductions",
			"parent": "TEST-UD-SLIP", "salary_component": COMPONENT, "amount": 1200,
			"additional_salary": request.additional_salary, "docstatus": 1})
		row.db_insert()
		with self.assertRaises(UniformDeductionError):
			self.resign(None, None)
		self.assertEqual(frappe.db.get_value(DOCTYPE, request.name, "status"), CONFIRMED)


	def test_left_a_year_ago_still_deducted(self):
		"""ClickUp 14yr2e595ga: Left status and an old Relieving Date do not block the deduction."""
		from unittest.mock import patch

		from frappe.utils import getdate

		relieving = getdate(add_years(nowdate(), -1))
		self.uniform(add_days(relieving, -60), 1400)
		self.resign(add_days(relieving, -30))
		request = self.request()
		self.assertEqual(request.status, PENDING)
		# relieved a year ago (set directly: ERPNext's Left checks on reports-to are not part of this rule)
		frappe.db.set_value("Employee", self.employee, {"status": "Left", "relieving_date": relieving})
		with patch("alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case.paid_slip",
		           side_effect=lambda employee, date: "SAL-FINAL" if getdate(date) == relieving else None):
			request.confirm()
		request.reload()
		self.assertEqual(request.status, CONFIRMED)
		self.assertGreater(getdate(request.payroll_date), relieving)
		salary = frappe.get_doc("Additional Salary", request.additional_salary)
		self.assertEqual((salary.docstatus, flt(salary.amount)), (1, 1400))
