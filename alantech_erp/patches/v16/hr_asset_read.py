"""HR can view the Asset list and open an asset (ClickUp: HR cannot view Asset List).

HR User and HR Manager had SELECT only on Asset (setup/asset_request_permissions.py), so an asset could be
picked in a handover but not listed, searched in the list, or opened. They now get Read on Asset, on every
site (an existing HR row is updated; a missing one is created). Write, create and delete stay with Asset's
own roles.
"""

import frappe

ROLES = ("HR User", "HR Manager")


def execute():
	from frappe.permissions import setup_custom_perms

	if not frappe.db.exists("DocType", "Asset"):
		return
	if not frappe.db.exists("Custom DocPerm", {"parent": "Asset"}):
		setup_custom_perms("Asset")  # copy the standard rows first, so they keep applying

	for role in ROLES:
		if not frappe.db.exists("Role", role):
			continue
		name = frappe.db.get_value("Custom DocPerm", {"parent": "Asset", "role": role, "permlevel": 0}, "name")
		if name:
			frappe.db.set_value("Custom DocPerm", name, {"select": 1, "read": 1})
		else:
			frappe.get_doc(
				{
					"doctype": "Custom DocPerm",
					"parent": "Asset",
					"parenttype": "DocType",
					"parentfield": "permissions",
					"role": role,
					"permlevel": 0,
					"select": 1,
					"read": 1,
				}
			).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Asset")
