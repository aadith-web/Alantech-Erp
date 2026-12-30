"""Leave Approval workflow: Reports To approves first, then HR Manager.

    Pending --Approve (the Leave Approver)--> Pending HR Approval --Approve (HR Manager)--> Approved
       |                                            |
       +--Reject (the Leave Approver)--> Rejected <-+--Reject (HR Manager)

The Leave Approver is the employee's Reports To user (setup/approvers.py). When it is the HR
Manager (no Reports To, or a manager without a user) or empty (the Managing Director), HR
Manager approves or rejects in one step: Pending --> Approved / Rejected.
Approved / Rejected submit the application with that status.

execute() runs on every migrate (hooks.py after_migrate) and only CREATES what is missing, so a
workflow changed later in the UI is never overwritten.
"""

import frappe
from frappe import _
from frappe.utils import escape_html

from alantech_erp.setup.leave_validation import HR_ROLES, can_process, check_past_dates, employee_user

WORKFLOW = "Leave Approval"
DOCTYPE = "Leave Application"
HR_ROLE = "HR Manager"
APPROVER_ROLE = "Leave Approver"

# the HR Manager's user, same rule as setup/approvers.hr_manager_user
HR_USER = (
	'frappe.db.get_value("Employee", {"designation": "HR Manager", "status": "Active", '
	'"user_id": ["is", "set"]}, "user_id", order_by="creation asc")'
)
IS_APPROVER = f"doc.leave_approver == frappe.session.user and doc.leave_approver != {HR_USER}"
HR_ONLY = f"not doc.leave_approver or doc.leave_approver == {HR_USER}"

STATES = [
	# state, docstatus, who may edit, status set on the application
	("Pending", 0, "Employee", None),
	("Pending HR Approval", 0, HR_ROLE, None),
	("Approved", 1, HR_ROLE, "Approved"),
	("Rejected", 1, HR_ROLE, "Rejected"),
	("Cancelled", 2, HR_ROLE, "Cancelled"),
]

TRANSITIONS = [
	# state, action, next state, role, condition
	("Pending", "Approve", "Pending HR Approval", APPROVER_ROLE, IS_APPROVER),
	("Pending", "Reject", "Rejected", APPROVER_ROLE, IS_APPROVER),
	("Pending", "Approve", "Approved", HR_ROLE, HR_ONLY),
	("Pending", "Reject", "Rejected", HR_ROLE, HR_ONLY),
	("Pending HR Approval", "Approve", "Approved", HR_ROLE, None),
	("Pending HR Approval", "Reject", "Rejected", HR_ROLE, None),
	("Approved", "Cancel", "Cancelled", HR_ROLE, None),
]

STATE_STYLE = {"Pending": "Warning", "Pending HR Approval": "Warning", "Approved": "Success",
	"Rejected": "Danger", "Cancelled": "Inverse"}


def leave_application_before_validate(doc, method=None):
	"""HRMS fills the Leave Approver only in the browser form. Fill it here too, so an application
	made any other way, or with the field cleared, still goes to Reports To before HR Manager."""
	if not doc.leave_approver and doc.employee:
		from hrms.hr.doctype.leave_application.leave_application import get_employee_leave_approver

		doc.leave_approver = get_employee_leave_approver(doc.employee)

	check_past_dates(doc)

# ---------------------------------------------------------------------- notifications
ADMIN_ROLES = {"System Manager"}


def _notify(users, doc, subject):
	if not users:
		return
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	enqueue_create_notification(
		frappe.get_all("User", filters={"name": ["in", list(users)]}, pluck="email"),
		{
			"type": "Alert",
			"document_type": DOCTYPE,
			"document_name": doc.name,
			"subject": subject,
			"from_user": frappe.session.user,
		},
	)


def notify_new_request(doc, method=None):
	"""Bell notification to the Leave Approver, HR and Admin."""
	if doc.status != "Open":
		return
	holders = frappe.get_all(
		"Has Role",
		filters={"role": ["in", list(HR_ROLES | ADMIN_ROLES)], "parenttype": "User"},
		pluck="parent",
	)
	users = set(
		frappe.get_all("User", filters={"name": ["in", holders], "enabled": 1}, pluck="name")
	)
	# someone limited to another company is not told about this request
	users = {u for u in users if frappe.has_permission(DOCTYPE, "read", doc=doc, user=u)}
	if doc.leave_approver:
		users.add(doc.leave_approver)
	users.discard(employee_user(doc.employee))
	_notify(users, doc, _("New leave request from {0}").format(escape_html(doc.employee_name)))


def notify_status_change(doc, method=None):
	"""Tell the employee once, when the request becomes Approved or Rejected."""
	before = doc.get_doc_before_save()
	if not before or before.status == doc.status or doc.status not in ("Approved", "Rejected"):
		return
	user = employee_user(doc.employee)
	if user:
		_notify([user], doc, _("Your leave request {0} was {1}").format(doc.name, _(doc.status)))


@frappe.whitelist()
def get_pending_reminders() -> list[dict]:
	"""Requests still waiting that the signed-in user can act on."""
	if not frappe.has_permission(DOCTYPE, "read"):
		return []
	rows = frappe.get_list(
		DOCTYPE,
		filters={"docstatus": 0, "status": "Open"},
		fields=["name", "employee", "employee_name", "leave_approver", "workflow_state",
			"leave_type", "from_date", "to_date"],
		limit_page_length=0,
	)
	user = frappe.session.user
	is_hr = bool((HR_ROLES | ADMIN_ROLES) & set(frappe.get_roles(user)))
	return [
		r
		for r in rows
		# after the approver has approved, only HR / Admin still have something to do
		if can_process(r, user) and (is_hr or r.workflow_state != "Pending HR Approval")
	]

def restrict_calendar():
	# otherwise the leave calendar shows colleagues' requests to employees
	frappe.db.set_single_value("HR Settings", "show_leaves_of_all_department_members_in_calendar", 0)

def execute():
	restrict_calendar()
	if frappe.db.exists("Workflow", WORKFLOW):
		return
	for state, *_rest in STATES:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state,
				"style": STATE_STYLE.get(state)}).insert(ignore_permissions=True)
	for action in {t[1] for t in TRANSITIONS}:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": WORKFLOW,
			"document_type": DOCTYPE,
			"is_active": 1,
			"workflow_state_field": "workflow_state",
			"send_email_alert": 1,
			"states": [
				{"state": s, "doc_status": str(ds), "allow_edit": role,
					"update_field": "status" if status else None, "update_value": status}
				for s, ds, role, status in STATES
			],
			"transitions": [
				{"state": s, "action": a, "next_state": n, "allowed": role, "condition": cond,
					"allow_self_approval": 1}
				for s, a, n, role, cond in TRANSITIONS
			],
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()