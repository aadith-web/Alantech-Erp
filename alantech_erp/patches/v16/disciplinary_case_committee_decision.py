"""Disciplinary Case: committee decision and approval rule (ClickUp 14yr2e58rwu).

The workflow made for 14yr2e58rwt had HR Manager approve, and Reject went to a Rejected state with
a "Return to Committee" step. Now only the case's approval authority can "Approve Decision" or
"Reject", and Reject goes straight back to Committee Hearing. The workflow's states and
transitions are replaced with the ones in disciplinary_case.py; cases left in Rejected move back
to Committee Hearing.
"""

import frappe

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc


def execute():
	if not frappe.db.exists("Workflow", dc.WORKFLOW):
		return  # after_migrate creates it with the new rules
	dc.ensure_states_and_actions()
	workflow = frappe.get_doc("Workflow", dc.WORKFLOW)
	rows = dc.workflow_rows()
	workflow.set("states", rows["states"])
	workflow.set("transitions", rows["transitions"])
	workflow.save(ignore_permissions=True)

	frappe.db.set_value(
		dc.DOCTYPE, {"status": "Rejected"}, "status", dc.COMMITTEE_HEARING, update_modified=False
	)
