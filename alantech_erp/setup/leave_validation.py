"""Block leave for a gender the Leave Type is not applicable to."""

import frappe
from frappe import _
from frappe.utils import cint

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


def validate_leave_application(doc, method=None):
	check_gender(doc)


def validate_leave_allocation(doc, method=None):
	# allocations made by a Leave Policy Assignment are not blocked here (it would stop the whole
	# policy for that employee); the Leave Application check above still stops them using it
	if doc.get("leave_policy_assignment"):
		return
	check_gender(doc)