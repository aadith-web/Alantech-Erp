"""Disciplinary Case: any employee can be the investigator (ClickUp 14yr2e58rwt).

The first version limited the Investigator to users with a "Disciplinary Investigator" role. The
workflow's investigator rows move to the Employee role, and the old role is deleted when no user
holds it.
"""

import frappe

OLD_ROLE = "Disciplinary Investigator"
WORKFLOW = "Disciplinary Case"


def execute():
	if frappe.db.exists("Workflow", WORKFLOW):
		workflow = frappe.get_doc("Workflow", WORKFLOW)
		changed = False
		for row in workflow.transitions:
			if row.allowed == OLD_ROLE:
				row.allowed, changed = "Employee", True
		for row in workflow.states:
			if row.allow_edit == OLD_ROLE:
				row.allow_edit, changed = "Employee", True
		if changed:
			workflow.save(ignore_permissions=True)

	if frappe.db.exists("Role", OLD_ROLE) and not frappe.db.exists("Has Role", {"role": OLD_ROLE, "parenttype": "User"}):
		frappe.delete_doc("Role", OLD_ROLE, ignore_permissions=True, force=True)
