import frappe

from alantech_erp.setup.approval_workflow import (
	STEPS_FIELD,
	SUBMITTER_FIELD,
	ensure_workflow_fields,
	new_workflow,
	workflow_name,
)

STEP_FIELDS = ("step_no", "band_from", "band_to", "workflow_state", "approver_role", "picked_field", "acting_field")


def execute():
	"""Move the steps of each Approval Flow to the Workflow of its document type, as set on the site,
	then remove the Approval Flow doctype. Its database table is left in place as a backup."""
	if not frappe.db.exists("DocType", "Approval Flow"):
		return
	ensure_workflow_fields()
	for flow in frappe.get_all("Approval Flow", fields=["name", "enabled", "submitter_role"]):
		_move(flow)
	frappe.delete_doc("DocType", "Approval Flow", force=True, ignore_permissions=True)


def _move(flow):
	rows = frappe.get_all(
		"Approval Flow Step",
		filters={"parent": flow.name, "parenttype": "Approval Flow"},
		fields=list(STEP_FIELDS),
		order_by="idx asc",
	)
	if not rows:
		return
	generated = workflow_name(flow.name)
	active = frappe.db.get_value("Workflow", {"document_type": flow.name, "is_active": 1})
	if active or frappe.db.exists("Workflow", generated):
		workflow = frappe.get_doc("Workflow", active or generated)
	elif flow.name in ("Quotation", "Purchase Order"):
		workflow = new_workflow(flow.name)
	else:
		print(f"Approval Flow {flow.name}: no workflow to move the steps to.")
		return

	if workflow.name == generated or workflow.is_new():
		workflow.is_active = flow.enabled
	elif not flow.enabled:
		return  # switched off, and the active workflow is not ours: leave it alone
	workflow.set(SUBMITTER_FIELD, flow.submitter_role)
	workflow.set(STEPS_FIELD, [{field: row[field] for field in STEP_FIELDS} for row in rows])
	workflow.save(ignore_permissions=True)
