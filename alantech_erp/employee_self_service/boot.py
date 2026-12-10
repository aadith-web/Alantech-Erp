"""Employee Self Service: the signed-in user's Employee, for the ESS number cards' dynamic filters
(`frappe.boot.alantech_employee`), the My Profile page, and the designation shown in the home
page's user menu (`frappe.boot.alantech_designation`). Hooked as extend_bootinfo."""

import frappe


def extend_bootinfo(bootinfo):
	bootinfo.alantech_employee = bootinfo.alantech_designation = ""
	if frappe.session.user in ("Guest", "Administrator"):
		return
	row = frappe.db.get_value(
		"Employee", {"user_id": frappe.session.user, "status": "Active"}, ["name", "designation"], as_dict=True
	)
	if row:
		bootinfo.alantech_employee = row.name
		bootinfo.alantech_designation = row.designation or ""
