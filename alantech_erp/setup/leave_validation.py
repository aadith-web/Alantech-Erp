"""Block leave for a gender the Leave Type is not applicable to."""

import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

GENDER_FIELD = {"Male": "alt_for_male", "Female": "alt_for_female"}
HR_ROLES = {"HR Manager", "HR User"}
MANAGER_ROLES = HR_ROLES | {"System Manager"}


def is_manager(user):
	return user == "Administrator" or bool(MANAGER_ROLES & set(frappe.get_roles(user)))


def employee_user(employee):
	return frappe.db.get_value("Employee", employee, "user_id") if employee else None


def can_process(doc, user=None):
	"""Assigned Leave Approver, HR or Admin. Nobody processes their own leave."""
	user = user or frappe.session.user
	if employee_user(doc.employee) == user:
		return False
	return is_manager(user) or doc.leave_approver == user


def is_applicable(leave_type, gender):
	field = GENDER_FIELD.get(gender)
	if not field or not leave_type:
		return True  # other genders / no type: no restriction
	value = frappe.db.get_value("Leave Type", leave_type, field)
	return value is None or bool(cint(value))


def check_gender(doc):
	gender = frappe.db.get_value("Employee", doc.employee, "gender")
	if not is_applicable(doc.leave_type, gender):
		frappe.throw(
			_("{0} is not applicable to {1} employees ({2}).").format(
				frappe.bold(doc.leave_type), _(gender), doc.employee_name or doc.employee
			),
			title=_("Leave Type Not Applicable"),
		)


def check_past_dates(doc):
	# only new requests or changed dates, so an older pending request can still be processed.
	# The flag is for server code (tests); a request from a browser or API cannot set it.
	if frappe.flags.alt_allow_past_leave:
		return
	today = getdate(nowdate())  # site time zone
	for field in ("from_date", "to_date"):
		value = doc.get(field)
		if value and (doc.is_new() or doc.has_value_changed(field)) and getdate(value) < today:
			frappe.throw(_("Leave cannot be applied for past dates."), title=_("Past Date"))


def check_processing_rights(doc):
	before = doc.get_doc_before_save()
	old_status = before.status if before else "Open"
	decided = doc.status != old_status and doc.status in ("Approved", "Rejected")
	moved = (
		before
		and doc.get("workflow_state") != before.get("workflow_state")
		and doc.get("workflow_state") in ("Pending HR Approval", "Approved", "Rejected")
	)
	if (decided or moved) and not can_process(doc):
		frappe.throw(
			_("You are not allowed to approve or reject this leave."),
			frappe.PermissionError,
		)


def check_leave_approver(doc):
	"""An employee cannot name any user they like as approver through the API."""
	if not doc.leave_approver or is_manager(frappe.session.user):
		return
	if not (doc.is_new() or doc.has_value_changed("leave_approver")):
		return
	employee = frappe.db.get_value(
		"Employee", doc.employee, ["leave_approver", "department"], as_dict=True
	)
	allowed = {employee.leave_approver}
	department = employee.department
	while department:
		allowed.update(
			frappe.get_all(
				"Department Approver",
				filters={"parent": department, "parentfield": "leave_approvers"},
				pluck="approver",
			)
		)
		department = frappe.db.get_value("Department", department, "parent_department")
	if doc.leave_approver not in allowed:
		frappe.throw(_("Select a Leave Approver set for this employee."))


def validate_leave_application(doc, method=None):
	check_gender(doc)
	check_processing_rights(doc)
	check_leave_approver(doc)


# ---------------------------------------------------------------------- visibility (hooks.py)
def leave_query_conditions(user=None):
	"""List views, reports and get_list: own requests and those assigned to the user."""
	user = user or frappe.session.user
	if is_manager(user):
		return ""
	u = frappe.db.escape(user)
	return (
		f"(`tabLeave Application`.leave_approver = {u} or `tabLeave Application`.employee in "
		f"(select name from `tabEmployee` where user_id = {u}))"
	)


def leave_has_permission(doc, ptype=None, user=None, **kwargs):
	"""One record, by form URL or API. True means "no objection": role permissions still apply."""
	user = user or frappe.session.user
	if is_manager(user) or not doc.employee:
		return True
	if employee_user(doc.employee) == user:
		return ptype not in ("submit", "cancel")
	return doc.leave_approver == user


def validate_leave_allocation(doc, method=None):
	# allocations made by a Leave Policy Assignment are not blocked here (it would stop the whole
	# policy for that employee); the Leave Application check above still stops them using it
	if doc.get("leave_policy_assignment"):
		return
	check_gender(doc)