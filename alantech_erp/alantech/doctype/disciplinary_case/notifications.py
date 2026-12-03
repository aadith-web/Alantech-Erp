# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Disciplinary Case notifications: bell + email to the person who has to act next.

The workflow's own email alert stays off (send_email_alert 0): it mails every user holding the
transition's role, and "Approve Decision" / "Refer to Committee" are Employee-role transitions
(narrowed by a condition), so every employee would get every case. Instead, from the case's
on_update:

    investigator assigned / changed        the investigator
    Under Investigation                    the investigator
    Suspended                              the investigator, HR Managers
    Committee Hearing                      HR Managers (after a Reject: with the remarks)
    Decision Pending Approval              the Reports To approver; HR Managers when there is none
    approver reassigned while pending      the new approver
    Pending HR Approval                    HR Managers except the Reports To approver
    Approved                               HR Managers (Apply Action / Clear and Close, letters)
    Closed                                 the employee (the case is now visible to them), the investigator
    Appealed                               HR Managers

The user who made the change is never notified; the employee the case is about only on Closed.
Sent with document.send_notification: bell always, email when an outgoing account is set up.
Overdue escalation reminders are in escalation.py.
"""

import frappe
from frappe import _
from frappe.utils import escape_html, formatdate, strip_html

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc


def hr_managers():
	from alantech_erp.alantech.doctype.document.document import get_hr_managers

	return get_hr_managers()


def notify_changes(case):
	"""Case on_update: what changed in this save, and who should hear about it."""
	before = case.get_doc_before_save()
	old_status = before.status if before else None
	if case.investigator and (not before or before.investigator != case.investigator) and case.status in (
		dc.OPEN, "Under Investigation", "Suspended"
	):
		send(case, [case.investigator], _("You are the investigator of Disciplinary Case {0}").format(case.name),
			_("You have been assigned to investigate this case. Record your findings and evidence on the case."))
	if before and old_status == case.status == dc.PENDING_APPROVAL and before.approval_authority != case.approval_authority:
		send(case, [case.approval_authority], _("Disciplinary Case {0} is waiting for your approval").format(case.name),
			_("The committee decision was handed to you for approval: {0}.").format(escape_html(_(case.decision or ""))))
	if before and old_status != case.status:
		status_changed(case, old_status)


def status_changed(case, old_status):
	status = case.status
	decision = escape_html(_(case.decision or ""))
	if status == "Under Investigation":
		send(case, [case.investigator], _("Investigation started: Disciplinary Case {0}").format(case.name),
			_("Record your findings, then use Refer to Committee."))
	elif status == dc.SUSPENDED:
		send(case, [case.investigator, *hr_managers()], _("Employee suspended: Disciplinary Case {0}").format(case.name),
			_("The employee is suspended from {0}.").format(formatdate(case.suspended_from) if case.suspended_from else "-"))
	elif status == dc.COMMITTEE_HEARING and old_status in dc.PENDING_STATES:
		remarks = escape_html(strip_html(case.approval_remarks or ""))
		send(case, hr_managers(), _("Decision rejected: Disciplinary Case {0}").format(case.name),
			_("The decision {0} was rejected and is back with the committee.").format(decision)
			+ (f" {_('Remarks')}: {remarks}" if remarks else ""))
	elif status == dc.COMMITTEE_HEARING:
		send(case, hr_managers(), _("Ready for the committee hearing: Disciplinary Case {0}").format(case.name),
			_("The investigation is done. Hold the hearing, record the decision and submit it for approval."))
	elif status == dc.PENDING_APPROVAL:
		approvers = [case.approval_authority] if case.approval_authority else hr_managers()
		send(case, approvers, _("Disciplinary Case {0} is waiting for your approval").format(case.name),
			_("The committee decided: {0}. Please approve or reject the decision.").format(decision))
	elif status == dc.PENDING_HR:
		send(case, [u for u in hr_managers() if u != case.approval_authority],
			_("Disciplinary Case {0} is waiting for HR Manager approval").format(case.name),
			_("The Reports To approver approved the decision {0}. Please approve or reject it.").format(decision))
	elif status == dc.APPROVED:
		next_step = _("Clear and Close") if case.decision == dc.CLEARED else _("Apply Action")
		send(case, hr_managers(), _("Decision approved: Disciplinary Case {0}").format(case.name),
			_("The decision {0} is approved. Next: {1}, and issue the letter if one is needed.").format(decision, next_step))
	elif status == dc.CLOSED:
		employee_user = frappe.db.get_value("Employee", case.employee, "user_id")
		send(case, [employee_user, case.investigator], _("Disciplinary Case {0} is closed").format(case.name),
			_("The case is closed. Decision: {0}.").format(decision), allow_employee=True)
	elif status == "Appealed":
		send(case, hr_managers(), _("Appeal on Disciplinary Case {0}").format(case.name),
			_("The decision {0} is appealed. Reopen the hearing or close the case.").format(decision))


def send(case, users, subject, text, allow_employee=False):
	from alantech_erp.alantech.doctype.document.document import send_notification

	employee_user = frappe.db.get_value("Employee", case.employee, "user_id")
	users = [
		u for u in users
		if u and u != frappe.session.user and (allow_employee or u != employee_user)
	]
	if not users:
		return
	who = escape_html(f"{case.employee_name} ({case.employee})")
	message = (
		f"<p>{text}</p>"
		f"<table style='margin:8px 0'>"
		f"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>{_('Employee')}</td><td><b>{who}</b></td></tr>"
		f"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>{_('Status')}</td><td><b>{escape_html(_(case.status))}</b></td></tr>"
		f"</table>"
	)
	send_notification(users, subject, message, case)
