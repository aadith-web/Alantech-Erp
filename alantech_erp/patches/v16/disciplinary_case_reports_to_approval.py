"""Disciplinary Case: two-step approval, the employee's Reports To then HR Manager (ClickUp
14yr2e58rwu, settled for 14yr2e58rwz on 2026-12-02).

Replaces the workflow's states and transitions with the ones in disciplinary_case.py, and fills
the Reports To approver on cases that have not been submitted for approval yet.
"""

import frappe

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc


def execute():
	dc.sync_workflow()
	for case in frappe.get_all(
		dc.DOCTYPE, filters={"status": ["in", dc.AUTHORITY_AUTO_STATES]}, fields=["name", "employee"]
	):
		user = dc.reports_to_approver(case.employee)
		details = dc.employee_of_user(user) if user else {}
		frappe.db.set_value(
			dc.DOCTYPE,
			case.name,
			{
				"approval_authority": user,
				"approval_authority_employee": details.get("employee"),
				"approval_authority_name": details.get("label"),
			},
			update_modified=False,
		)
