"""Uniform / asset recovery deductions for Left employees (ClickUp 14yr2e595ga,
https://app.clickup.com/t/1300450000005275/14yr2e595ga).

HRMS refuses an Additional Salary whose Payroll Date is after the employee's Relieving Date. A deduction
for a damaged asset or an issued uniform must still be made when the employee left long ago (their final
salary slip already processed): the Left status and the Relieving Date must not block it. So an
Additional Salary made by one of the recovery documents below skips that one check; every other HRMS
check (joining date, Salary Structure Assignment, duplicates, Inactive employee...) still runs, and
any other Additional Salary is checked as before.

Hooked in hooks.py: override_doctype_class["Additional Salary"].
"""

import frappe
from frappe import _
from frappe.utils import getdate

from hrms.payroll.doctype.additional_salary.additional_salary import AdditionalSalary

# documents whose Additional Salary recovers an asset or a uniform from salary
RECOVERY_DOCTYPES = ("Asset Salary Deduction", "Uniform Deduction", "Employee Uniform Issue")


class AlantechAdditionalSalary(AdditionalSalary):
	def validate_dates(self):
		if self.ref_doctype not in RECOVERY_DOCTYPES:
			return super().validate_dates()

		# HRMS's validate_dates without the Relieving Date limits
		self.validate_from_to_dates("from_date", "to_date")
		if self.is_recurring and not (self.from_date and self.to_date):
			frappe.throw(_("From and to dates are mandatory for recurring type additional salaries."))
		elif not self.is_recurring and not self.payroll_date:
			frappe.throw(_("Payroll date is mandatory for non-recurring type additional salaries."))

		joining = frappe.db.get_value("Employee", self.employee, "date_of_joining")
		if joining:
			if self.payroll_date and getdate(self.payroll_date) < getdate(joining):
				frappe.throw(_("Payroll date can not be less than employee's joining date."))
			elif self.from_date and getdate(self.from_date) < getdate(joining):
				frappe.throw(_("From date can not be less than employee's joining date."))
