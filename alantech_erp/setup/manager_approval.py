# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Shared pieces of the "employee submits, reporting manager approves" workflows
(Goal Approval: setup/goal_kpi.py; Development Plan Approval: alantech/doctype/development_plan).

* Workflow conditions on `doc.employee`: the employee's own user, the Reports To user.
* share_with_manager: an employee sees only their own records (Employee user permission), so the
  Reports To user gets the document shared when it is submitted to them.
* notify: a bell notification (Notification Log). Workflow e-mails are off in these workflows: the
  approver depends on the employee, which role-based workflow e-mails cannot follow.
* create_workflow: create-only (a workflow changed later in the UI is never overwritten).
"""

import frappe

# conditions run with frappe.safe_eval (frappe.db.get_value and frappe.session only)
EMPLOYEE_USER = 'frappe.db.get_value("Employee", doc.employee, "user_id")'
REPORTS_TO_USER = (
	'frappe.db.get_value("Employee", frappe.db.get_value("Employee", doc.employee, "reports_to") or "", "user_id")'
)
IS_OWN = f"{EMPLOYEE_USER} == frappe.session.user"
IS_MANAGER = f"({REPORTS_TO_USER} or '') == frappe.session.user and not ({IS_OWN})"
NOT_OWN = f"not ({IS_OWN})"


def employee_user(employee):
	return employee and frappe.db.get_value("Employee", employee, "user_id")


def manager_user(employee):
	"""The Reports To employee's user, unless it is the employee's own user."""
	reports_to = employee and frappe.db.get_value("Employee", employee, "reports_to")
	user = reports_to and frappe.db.get_value("Employee", reports_to, "user_id")
	return user if user and user != employee_user(employee) else None


def share_with_manager(doc, submit=0):
	user = manager_user(doc.employee)
	if user:
		frappe.share.add_docshare(
			doc.doctype, doc.name, user, read=1, write=1, submit=submit, flags={"ignore_share_permission": True}
		)
	return user


def notify(user, doc, subject):
	if not user or user == frappe.session.user:
		return
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	enqueue_create_notification(
		user,
		{
			"type": "Alert",
			"document_type": doc.doctype,
			"document_name": doc.name,
			"subject": subject,
			"from_user": frappe.session.user,
		},
	)


def state_change(doc, field="workflow_state"):
	"""(old, new) workflow state of a document being saved."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	return (before.get(field) if before else None), doc.get(field)


def create_workflow(name, doctype, states, transitions, styles, state_field="workflow_state"):
	"""states: (state, docstatus, roles allowed to edit); transitions: (state, action, next, role, condition).
	state_field: the doctype's own Select field may hold the state (e.g. "status")."""
	if frappe.db.exists("Workflow", name):
		return
	for state, style in styles.items():
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in {t[1] for t in transitions}:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)
	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": name,
			"document_type": doctype,
			"is_active": 1,
			"workflow_state_field": state_field,
			"send_email_alert": 0,
			"states": [
				{"state": state, "doc_status": str(docstatus), "allow_edit": role}
				for state, docstatus, roles in states
				for role in roles
			],
			"transitions": [
				{"state": s, "action": a, "next_state": n, "allowed": role, "condition": cond, "allow_self_approval": 1}
				for s, a, n, role, cond in transitions
			],
		}
	).insert(ignore_permissions=True)
