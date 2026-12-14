"""Once: HR Manager, HR User and Managing Director get the user / role management rights
(setup/user_management.py GRANTS, ClickUp 14yr2e5942j), also where a row already existed with fewer
rights (HRMS gives HR Manager / HR User read-only rows on Role). Later runs of
user_management.execute() are create-only, so a right removed afterwards stays removed."""

import frappe

from alantech_erp.setup import user_management


def execute():
	user_management.execute()
	for doctype, levels in user_management.GRANTS.items():
		for role in user_management.ROLES:
			for level, rights in levels.items():
				key = {"parent": doctype, "role": role, "permlevel": level, "if_owner": 0}
				if frappe.db.exists("Custom DocPerm", key):
					frappe.db.set_value("Custom DocPerm", key, {right: 1 for right in rights})
		frappe.clear_cache(doctype=doctype)
