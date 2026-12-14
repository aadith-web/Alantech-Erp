# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Escalation of overdue Disciplinary Cases (ClickUp https://app.clickup.com/t/14yr2e58rwy).

Every open case has a due date: HR Settings > Disciplinary Case Due (Days) (default 7) after it
entered its current status (set_due_date, from the case's validate). Moving the case on starts a
new due date and clears the escalation. Closed cases have none.

escalate_overdue_cases (daily, hooks.py scheduler_events) takes each open case past its due date
one level up and gives the next level a new due date:

    Level 1 - Reports To         the employee's Reports To (skipped when that is the person the
                                 case is waiting for: the investigator / the Reports To approver)
    Level 2 - HR Manager         setup/approvers.hr_manager_user
    Level 3 - Managing Director  the first active employee with that designation

A level without a person (or the employee themselves, or the person already escalated to) is
skipped. The person escalated to gets a bell + email (document.send_notification) and a ToDo on
the case, and may read the case (disciplinary_case.has_permission). Past Level 3 the same person
is reminded again each time the case is overdue. Levels and days confirmed on 2026-12-03 (ClickUp
14yr2e58rwz).
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import add_days, cint, escape_html, formatdate, today

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc

LEVELS = ("Level 1 - Reports To", "Level 2 - HR Manager", "Level 3 - Managing Director")
DUE_DAYS_FIELD = "alt_disciplinary_due_days"
DEFAULT_DUE_DAYS = 7
MD_DESIGNATION = "Managing Director"

CUSTOM_FIELDS = {
	"HR Settings": [
		{
			"fieldname": DUE_DAYS_FIELD,
			"fieldtype": "Int",
			"label": "Disciplinary Case Due (Days)",
			"default": str(DEFAULT_DUE_DAYS),
			"non_negative": 1,
			"insert_after": "alt_default_notice_days",
			"description": "Days a Disciplinary Case may stay in one status (and at each escalation level) "
			"before it escalates to the next authority.",
		}
	]
}


def due_days():
	saved = frappe.db.sql(
		"select value from `tabSingles` where doctype = 'HR Settings' and field = %s", DUE_DAYS_FIELD
	)
	return cint(saved[0][0]) if saved and cint(saved[0][0]) > 0 else DEFAULT_DUE_DAYS


def set_due_date(case):
	"""Case validate: a new case or a new status starts a new due date and clears the escalation."""
	before = case.get_doc_before_save()
	if before and before.status == case.status:
		return
	case.escalation_level = None
	case.escalated_to = None
	case.escalated_on = None
	case.escalation_due_date = None if case.status == dc.CLOSED else add_days(today(), due_days())


# ---------------------------------------------------------------------- who
def managing_director_user():
	return frappe.db.get_value(
		"Employee",
		{"designation": MD_DESIGNATION, "status": "Active", "user_id": ["is", "set"]},
		"user_id",
		order_by="creation asc",
	)


def level_user(case, level):
	from alantech_erp.setup.approvers import hr_manager_user

	if level == LEVELS[0]:
		user = dc.manager_user_of(case.employee)
		return None if user and user == waiting_for(case) else user
	if level == LEVELS[1]:
		return hr_manager_user()
	return managing_director_user()


def waiting_for(case):
	"""The person the case is waiting on in its status, when it is one person."""
	if case.status in ("Under Investigation", "Suspended"):
		return case.investigator
	if case.status == dc.PENDING_APPROVAL:
		return case.approval_authority
	return None


def next_level(case):
	"""(level, user) above the current one, skipping levels without a usable person; None at the top."""
	employee_user = frappe.db.get_value("Employee", case.employee, "user_id")
	start = LEVELS.index(case.escalation_level) + 1 if case.escalation_level in LEVELS else 0
	for level in LEVELS[start:]:
		user = level_user(case, level)
		if user and user not in (employee_user, case.escalated_to) and frappe.db.get_value(
			"User", user, "enabled"
		):
			return level, user
	return None


# ---------------------------------------------------------------------- scheduler
def overdue_cases():
	return frappe.get_all(
		dc.DOCTYPE,
		filters={"status": ["!=", dc.CLOSED], "escalation_due_date": ["<", today()]},
		pluck="name",
	)


def escalate_overdue_cases():
	for name in overdue_cases():
		try:
			escalate(frappe.get_doc(dc.DOCTYPE, name))
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Disciplinary Case escalation failed: {name}")


def escalate(case):
	"""One step up (or, at the top, a reminder to the same person) and a new due date."""
	step = next_level(case)
	if step:
		level, user = step
	else:
		level, user = case.escalation_level, case.escalated_to
		if not user:  # nobody above at all: HR Managers
			from alantech_erp.alantech.doctype.document.document import get_hr_managers

			users = get_hr_managers()
			user = users[0] if users else None
	if not user:
		return
	overdue_since = case.escalation_due_date
	case.db_set(
		{
			"escalation_level": level,
			"escalated_to": user,
			"escalated_on": today(),
			"escalation_due_date": add_days(today(), due_days()),
		}
	)
	notify(case, user, level, overdue_since, repeat=not step)


def notify(case, user, level, overdue_since, repeat=False):
	from alantech_erp.alantech.doctype.document.document import send_notification

	from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import (
		render_notification,
	)

	who = f"{case.employee_name} ({case.employee})"
	details = [
		(_("Employee"), who),
		(_("Status"), _(case.status)),
		(_("Due since"), formatdate(overdue_since) if overdue_since else None),
		(_("Escalation"), _(level) if level else None),
		(_("Investigator"), case.investigator_name),
	]
	rows = "".join(
		f"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>{label}</td><td><b>{escape_html(str(value))}</b></td></tr>"
		for label, value in details
		if value
	)
	headline = (
		_("Reminder: this disciplinary case is still overdue.") if repeat
		else _("This disciplinary case has passed its due date and is escalated to you.")
	)
	subject, message = render_notification("disciplinary_overdue", {
		"case": case.name, "status": _(case.status), "headline": headline, "details_rows": rows,
	})
	send_notification([user], subject, message, case)
	if not frappe.db.exists(
		"ToDo", {"allocated_to": user, "reference_type": dc.DOCTYPE, "reference_name": case.name, "status": "Open"}
	):
		frappe.get_doc(
			{
				"doctype": "ToDo",
				"allocated_to": user,
				"assigned_by": "Administrator",
				"reference_type": dc.DOCTYPE,
				"reference_name": case.name,
				"description": _("Overdue disciplinary case {0} ({1}): {2}").format(case.name, who, _(case.status)),
				"date": today(),
				"priority": "High",
				"status": "Open",
			}
		).insert(ignore_permissions=True)
	case.add_comment(
		"Info", _("Overdue since {0}: escalated to {1} ({2}).").format(
			formatdate(overdue_since) if overdue_since else "-", frappe.utils.get_fullname(user), _(level or "")
		),
	)


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	# a Single's default is not stored by itself: save it once, never over HR's value
	if not frappe.db.sql(
		"select 1 from `tabSingles` where doctype = 'HR Settings' and field = %s", DUE_DAYS_FIELD
	):
		frappe.db.set_single_value("HR Settings", DUE_DAYS_FIELD, DEFAULT_DUE_DAYS)
	# open cases made before escalation existed get a due date from today
	for name in frappe.get_all(
		dc.DOCTYPE, filters={"status": ["!=", dc.CLOSED], "escalation_due_date": ["is", "not set"]}, pluck="name"
	):
		frappe.db.set_value(
			dc.DOCTYPE, name, "escalation_due_date", add_days(today(), due_days()), update_modified=False
		)
