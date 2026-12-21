# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Asset Request for HR: "Insufficient Permission for Asset Category" (ClickUp 14yr2e58tdm).

HR opens an employee's Asset Request (e.g. from the notification) and edits the Asset Category:
the Link field searches Asset Category (frappe.desk.search / validate_link_and_fetch), which needs at
least the "select" right, and ERPNext gives Asset Category only to the Accounts / Quality / Item
Manager roles. The return requests' Asset field had the same gap (Asset).

execute() (after_migrate) gives SELECT only, so the role can pick and validate the value but cannot
open, list or read the records:
- Asset Category: HR User, HR Manager, and Employee (an employee's own Issue request in the desk form);
- Asset: HR User and HR Manager get Read as well (patches/v16/hr_asset_read.py): HR lists, searches and
  opens assets to pick them in an Employee Asset Handover. Employees return their assets from their
  profile, which lists only what they hold.
Create-only: a permission row changed later in Role Permissions Manager is kept.
"""

import frappe

GRANTS = {
	"Asset Category": ("HR User", "HR Manager", "Employee"),
	"Asset": ("HR User", "HR Manager"),  # read too, see hr_asset_read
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
					"select": 1,
					"read": 1 if doctype == "Asset" else 0,  # Custom DocPerm defaults read to 1
				}
			).insert(ignore_permissions=True)
			changed = True
		if changed:
			frappe.clear_cache(doctype=doctype)
