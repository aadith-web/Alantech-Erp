"""Asset Request raised by an employee: Employee is the signed-in user's own record and Status is
HR's to change.

HR (submit right on Asset Request) and System Manager are not restricted. The form fills and locks
the two fields (public/js/asset_request.js); this refuses the same changes made any other way (API,
bulk edit). Approving / rejecting without the submit right is already refused by HRMS.
"""

import frappe
from frappe import _

REQUEST = "Asset Request"


def is_unrestricted() -> bool:
	return "System Manager" in frappe.get_roles() or bool(frappe.has_permission(REQUEST, "submit"))


def validate(doc, method=None):
	"""doc_events Asset Request validate"""
	if doc.flags.ignore_permissions or is_unrestricted():
		return

	before = doc.get_doc_before_save()
	if before:
		employee, status = before.employee, before.status
	else:
		employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"}, "name")
		status = "Open"
		if not employee:
			frappe.throw(
				_("Your login is not linked to an active Employee record. Ask HR to link it."),
				frappe.PermissionError,
			)

	if doc.employee != employee:
		frappe.throw(_("You can raise an Asset Request only for yourself"), frappe.PermissionError)
	if doc.status != status:
		frappe.throw(_("Only HR can change the Status of an Asset Request"), frappe.PermissionError)
