"""Employee record (Overview tab and the rest of the form): own record only for an employee
(ClickUp: Employee can see other employees' Overview, High / privacy).

The Employee role had read on every Employee record, so any employee could open another employee's
Overview. Now:
- HR (HR User, HR Manager, HR Executive), Managing Director, Finance / Accounts (Accounts User,
  Accounts Manager, Accountant, Accounts Head, Finance Manager, Finance Manager Approver), System
  Manager and Administrator: every employee, as before.
- Everyone else: their own Employee record (user_id), and the records of their direct reports
  (Reports To = their own employee), so a manager keeps the team they approve. Deeper levels of the
  team are not included.

Hooked in hooks.py: has_permission and permission_query_conditions for "Employee". Write rights stay as
the role permissions give them; this only narrows who can read an Employee record.
"""

import frappe

ALL_EMPLOYEES_ROLES = {
	"HR User",
	"HR Manager",
	"HR Executive",
	"Managing Director",
	"Accounts User",
	"Accounts Manager",
	"Accounts Head",
	"Accountant",
	"Finance Manager",
	"Finance Manager Approver",
	"System Manager",
}


def sees_all_employees(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(ALL_EMPLOYEES_ROLES & set(frappe.get_roles(user)))


def own_employee(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name") if user else None


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if sees_all_employees(user):
		return ""
	conditions = ["`tabEmployee`.`user_id` = {0}".format(frappe.db.escape(user))]
	me = own_employee(user)
	if me:
		conditions.append("`tabEmployee`.`reports_to` = {0}".format(frappe.db.escape(me)))
	return "({0})".format(" or ".join(conditions))


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if sees_all_employees(user):
		return True
	if not doc:
		return None  # list / new: the query condition above decides
	if doc.get("user_id") == user:
		return True
	me = own_employee(user)
	return bool(me) and doc.get("reports_to") == me
