"""Employee login: "Insufficient Permission for Branch" on the Employee form.

The Employee form shows the employee's Branch (a Link). The Employee role had no permission on
Branch at all, so opening the form, or a link to it, raised the error for every employee.

execute() (after_migrate) gives the Employee role READ and SELECT on Branch: a branch is a shared
office name (Company, Department and Designation work the same way). Create-only: a permission row
changed later in Role Permissions Manager is kept.
"""

import frappe

GRANTS = {
	"Branch": ("Employee",),
}


def execute():
	from frappe.permissions import setup_custom_perms

	for doctype, roles in GRANTS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		changed = False
		for role in roles:
			if not frappe.db.exists("Role", role):
				continue
			if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
				continue
			if not frappe.db.exists("Custom DocPerm", {"parent": doctype}):
				setup_custom_perms(doctype)  # first custom row: copy the standard ones so they keep applying
				if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
					continue
			frappe.get_doc(
				{
					"doctype": "Custom DocPerm",
					"parent": doctype,
					"parenttype": "DocType",
					"parentfield": "permissions",
					"role": role,
					"permlevel": 0,
					"read": 1,
					"select": 1,
				}
			).insert(ignore_permissions=True)
			changed = True
		if changed:
			frappe.clear_cache(doctype=doctype)
