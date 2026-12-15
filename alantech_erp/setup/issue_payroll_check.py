"""No uniform / asset issue before the employee's payroll is set up (ClickUp 14yr2e595ga,
https://app.clickup.com/t/1300450000005275/14yr2e595ga).

A uniform or an asset issued to an employee may later be deducted from salary (a damaged asset, a
reissued uniform, a uniform of a resignation within the deduction period). So an Employee Uniform Issue
and an Employee Asset Handover of type Issue are refused, with "Cannot issue - Payroll / Salary Structure
not completed", unless the employee has:

- every payroll field of the Employee record filled (setup/employee_payroll_fields.py), and
- a submitted Salary Structure Assignment in force on the issue date.

Called from the validate of both doctypes. Tests skip the check unless frappe.flags.alt_check_issue_payroll
is set, like the payroll-field check of employee_payroll_fields.check_employees.
"""

import frappe
from frappe import _
from frappe.utils import formatdate, get_link_to_form, getdate, nowdate

from alantech_erp.setup.employee_payroll_fields import missing_payroll_fields

MESSAGE = "Cannot issue - Payroll / Salary Structure not completed"


class PayrollNotCompletedError(frappe.ValidationError):
	pass


def payroll_problems(employee, date=None):
	"""What is still to be done before payroll can deduct from `employee` on `date`; empty when ready."""
	date = getdate(date or nowdate())
	problems = []
	missing = missing_payroll_fields(employee)
	if missing:
		problems.append(_("Payroll details missing in Employee {0}: {1}").format(
			get_link_to_form("Employee", employee), ", ".join(missing)))
	if not frappe.db.exists("Salary Structure Assignment",
	                        {"employee": employee, "docstatus": 1, "from_date": ["<=", date]}):
		problems.append(_("No submitted Salary Structure Assignment from {0} or earlier").format(formatdate(date)))
	return problems


def check_payroll_completed(employee, date=None):
	if not employee or (frappe.flags.in_test and not frappe.flags.alt_check_issue_payroll):
		return
	problems = payroll_problems(employee, date)
	if problems:
		frappe.throw(
			_(MESSAGE) + "<ul>" + "".join(f"<li>{p}</li>" for p in problems) + "</ul>",
			PayrollNotCompletedError,
			title=_("Payroll / Salary Structure Not Completed"),
		)
