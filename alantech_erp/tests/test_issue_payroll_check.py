"""Uniform / asset issue needs completed payroll, and recovery deductions after the Relieving Date
(ClickUp 14yr2e595ga, https://app.clickup.com/t/1300450000005275/14yr2e595ga).

Unit tests (no DB writes): setup/issue_payroll_check.check_payroll_completed and
setup/recovery_additional_salary.AlantechAdditionalSalary.validate_dates. The flows (uniform issue, asset
handover, damaged-asset and uniform deductions of a Left employee) are tested in
test_employee_uniform_issue, test_asset_salary_deduction and test_uniform_deduction.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_issue_payroll_check
"""

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import add_days, add_years, nowdate

from alantech_erp.setup import issue_payroll_check
from alantech_erp.setup.issue_payroll_check import MESSAGE, PayrollNotCompletedError, check_payroll_completed
from alantech_erp.setup.recovery_additional_salary import RECOVERY_DOCTYPES, AlantechAdditionalSalary

MODULE = "alantech_erp.setup.issue_payroll_check"


class UnitTestIssuePayrollCheck(UnitTestCase):
	def setUp(self):
		frappe.flags.alt_check_issue_payroll = True
		self.addCleanup(setattr, frappe.flags, "alt_check_issue_payroll", None)

	def check(self, missing=(), has_structure=True):
		with patch(f"{MODULE}.missing_payroll_fields", return_value=list(missing)), \
				patch.object(issue_payroll_check.frappe.db, "exists", return_value=has_structure):
			check_payroll_completed("EMP-TEST", nowdate())

	def test_completed_payroll_allows_issue(self):
		self.check()

	def test_missing_salary_structure_blocks_issue(self):
		with self.assertRaisesRegex(PayrollNotCompletedError, MESSAGE) as ctx:
			self.check(has_structure=False)
		self.assertIn("Salary Structure Assignment", str(ctx.exception))

	def test_missing_payroll_fields_block_issue(self):
		with self.assertRaisesRegex(PayrollNotCompletedError, MESSAGE) as ctx:
			self.check(missing=["Salary Mode", "Grade"])
		self.assertIn("Salary Mode, Grade", str(ctx.exception))

	def test_both_problems_listed(self):
		with self.assertRaises(PayrollNotCompletedError) as ctx:
			self.check(missing=["Grade"], has_structure=False)
		self.assertEqual(str(ctx.exception).count("<li>"), 2)

	def test_skipped_in_tests_without_flag(self):
		frappe.flags.alt_check_issue_payroll = None
		self.check(missing=["Grade"], has_structure=False)  # no error

	def test_no_employee_skipped(self):
		check_payroll_completed(None)


class UnitTestRecoveryAdditionalSalary(UnitTestCase):
	def additional_salary(self, ref_doctype, payroll_date):
		doc = AlantechAdditionalSalary({"doctype": "Additional Salary", "employee": "EMP-TEST", "is_recurring": 0,
		                                "payroll_date": payroll_date, "ref_doctype": ref_doctype})
		return doc

	def employee(self, joining, relieving):
		"""Employee EMP-TEST's dates; every other lookup goes to the database."""
		values = {"date_of_joining": joining, "relieving_date": relieving}
		real_get_value = frappe.db.get_value

		def get_value(*args, **kwargs):
			if not (args and args[0] == "Employee" and len(args) > 1 and args[1] == "EMP-TEST"):
				return real_get_value(*args, **kwargs)
			fields = args[2] if len(args) > 2 else kwargs.get("fieldname")
			if isinstance(fields, (list, tuple)):
				return tuple(values.get(f) for f in fields)
			return values.get(fields)

		return patch.object(frappe.db, "get_value", side_effect=get_value)

	def test_recovery_after_relieving_date_allowed(self):
		relieved = add_years(nowdate(), -1)
		with self.employee(add_years(nowdate(), -5), relieved):
			for doctype in RECOVERY_DOCTYPES:
				self.additional_salary(doctype, nowdate()).validate_dates()  # no error

	def test_other_additional_salary_after_relieving_date_refused(self):
		with self.employee(add_years(nowdate(), -5), add_years(nowdate(), -1)):
			with self.assertRaisesRegex(frappe.ValidationError, "relieving date"):
				self.additional_salary(None, nowdate()).validate_dates()

	def test_recovery_before_joining_date_still_refused(self):
		with self.employee(nowdate(), None):
			with self.assertRaisesRegex(frappe.ValidationError, "joining date"):
				self.additional_salary("Asset Salary Deduction", add_days(nowdate(), -1)).validate_dates()

	def test_override_installed(self):
		self.assertIsInstance(frappe.new_doc("Additional Salary"), AlantechAdditionalSalary)
