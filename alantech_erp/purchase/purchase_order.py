"""Purchase Order approval: picked Operations Manager (with cover), then the role steps by band.

The steps and band limits are the Approval Steps of the workflow, whose transitions are built from them
(setup/approval_workflow.py). The band is stored on the PO while it is a draft (or rejected).
"""

from alantech_erp.setup.approval_workflow import BAND_FIELD, band_of, first_state, flow_rows
from alantech_erp.sales.approval_routing import note_routing, route_picked, step_for, validate_picked

DOCTYPE = "Purchase Order"


def validate(doc, method=None):
	if doc.docstatus == 0 and doc.get("workflow_state") in (None, "", "Draft", "Rejected", first_state(DOCTYPE)):
		doc.set(BAND_FIELD, band_of(flow_rows(DOCTYPE), doc.base_grand_total))

	step = step_for(DOCTYPE, doc.get("workflow_state"))
	if not step or not step.get("picked"):
		return  # draft, rejected and the role-only steps need no picked approver

	before = doc.get_doc_before_save()
	validate_picked(doc, step)  # the operations approver must be picked and hold the role
	acting = route_picked(doc, step)  # the picked approver, or their cover while away
	previous = before.get(step["acting"]) if before else None
	doc.set(step["acting"], acting)
	if before and previous != acting:
		note_routing(doc, step)
