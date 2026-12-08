# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Probation ending: remind the HR Manager and the department head (ClickUp 14yr2e58rwp).

Daily (scheduler_events): every Active employee whose Confirmation Date (final_confirmation_date,
setup/employee_dates.py) falls within the next 30 days gets, once:
    - an email + bell notification to every HR Manager and the department head: employee, probation
      end date, days left, and that the confirmation process must start;
    - a ToDo for the department head (HR Managers when the employee has no department head).
Department head: the Leave Approvers of the employee's Department (HRMS Department Approver table);
when there are none, the user of the employee's Reports To manager.
No repeats: an employee is skipped while a ToDo for that Confirmation Date exists (open or closed).
If the Confirmation Date is changed (e.g. probation extended), a new reminder goes out for the new date.

Run by hand:  bench --site <site> execute alantech_erp.hr.probation.send_probation_alerts
Email goes out only when an outgoing Email Account is set up; the bell notification and ToDo always.
"""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, escape_html, formatdate, getdate, today

from alantech_erp.alantech.doctype.document.document import get_hr_managers, send_notification

DAYS_AHEAD = 30
CONFIRMATION = "final_confirmation_date"
TODO_PREFIX = "Probation ends on"


def send_probation_alerts():
	"""Daily job. Returns the employees reminded (for the bench command / tests)."""
	start = getdate(today())
	employees = frappe.get_all(
		"Employee",
		filters={"status": "Active", CONFIRMATION: ["between", [start, add_days(start, DAYS_AHEAD)]]},
		fields=["name", "employee_name", "department", "designation", "date_of_joining", "reports_to", "company",
			CONFIRMATION],
		order_by=f"{CONFIRMATION} asc",
	)
	reminded = []
	for employee in employees:
		try:
			if alert_probation_ending(employee):
				reminded.append(employee.name)
		except Exception:
			frappe.log_error(title=f"Probation alert failed for {employee.name}")
	return reminded


def todo_description(employee):
	return _("{0} {1} for {2} ({3}): start the confirmation process.").format(
		TODO_PREFIX, formatdate(employee.get(CONFIRMATION)), employee.employee_name, employee.name)


def already_reminded(employee):
	"""A ToDo for this employee and this Confirmation Date exists (any status but Cancelled).

	The date in the description is in the site's date format at the time it was written; it is
	matched in every format the site has used (dd-mm-yyyy before, dd/mm/yyyy now).
	"""
	date = employee.get(CONFIRMATION)
	texts = {formatdate(date), formatdate(date, "dd-MM-yyyy"), formatdate(date, "dd/MM/yyyy")}
	return any(
		frappe.db.exists("ToDo", {
			"reference_type": "Employee",
			"reference_name": employee.name,
			"description": ["like", f"{TODO_PREFIX} {text}%"],
			"status": ["!=", "Cancelled"],
		})
		for text in texts
	)


def department_heads(employee):
	"""Leave Approvers of the employee's department, else the Reports To manager's user."""
	users = []
	if employee.department:
		users = frappe.get_all(
			"Department Approver",
			filters={"parenttype": "Department", "parent": employee.department, "parentfield": "leave_approvers"},
			pluck="approver",
			order_by="idx asc",
		)
	if not users and employee.reports_to:
		user = frappe.db.get_value("Employee", employee.reports_to, "user_id")
		users = [user] if user else []
	enabled = set(frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1}, pluck="name"))
	return [u for u in dict.fromkeys(users) if u in enabled and u not in ("Administrator", "Guest")]


def alert_probation_ending(employee):
	if already_reminded(employee):
		return False

	heads = department_heads(employee)
	hr_managers = get_hr_managers()
	end = employee.get(CONFIRMATION)
	days = date_diff(end, today())
	who = f"{employee.employee_name} ({employee.name})"
	when = _("today") if days == 0 else _("in {0} day(s)").format(days)

	subject = _("Probation ending: {0} on {1}").format(who, formatdate(end))
	details = [
		(_("Employee"), who),
		(_("Department"), employee.department),
		(_("Designation"), employee.designation),
		(_("Date of Joining"), formatdate(employee.date_of_joining) if employee.date_of_joining else None),
		(_("Probation End / Confirmation Date"), formatdate(end)),
	]
	rows = "".join(
		f"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>{label}</td><td><b>{escape_html(str(value))}</b></td></tr>"
		for label, value in details if value)
	message = (
		_("The probation of {0} ends {1}.").format(escape_html(who), when)
		+ f"<table style='margin:8px 0'>{rows}</table>"
		+ _("Please start the confirmation process: review the employee's performance and confirm, extend the "
			"probation, or end the employment before the Confirmation Date.")
	)

	doc = frappe.get_doc("Employee", employee.name)
	send_notification(heads + hr_managers, subject, message, doc)

	# the ToDo is the department head's reminder, and the marker that this employee was reminded
	for user in heads or hr_managers or ["Administrator"]:
		frappe.get_doc({
			"doctype": "ToDo",
			"allocated_to": user,
			"assigned_by": "Administrator",
			"reference_type": "Employee",
			"reference_name": employee.name,
			"description": todo_description(employee),
			"date": end,
			"priority": "Medium",
			"status": "Open",
		}).insert(ignore_permissions=True)
	return True
