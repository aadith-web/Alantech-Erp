# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Quotation and Purchase Order: submitted and cancelled by a user only through a step of the workflow.

Taking a step that submits or cancels needs the Submit / Cancel right (setup/role_needs.py). With that
right alone the API could submit a document that nobody approved: Frappe then sets the first submitted
state itself. The desk does not offer it, this stops it on the server.

Quotation, Purchase Order: before_submit, before_cancel (hooks.py).
"""

import frappe
from frappe import _
from frappe.utils import cint


def called_by_user():
	"""In a web request, not an import, a scheduled job or a script."""
	return bool(getattr(frappe.local, "request", None)) and frappe.session.user != "Administrator"


def check(doc, method=None):
	from frappe.model.workflow import get_transitions, get_workflow_name

	name = get_workflow_name(doc.doctype)
	if not name or not called_by_user():
		return
	workflow = frappe.get_cached_doc("Workflow", name)
	if not any(cint(s.doc_status) == doc.docstatus for s in workflow.states):
		return  # e.g. cancelling a Purchase Order is not a step of its workflow
	field = workflow.workflow_state_field
	saved = frappe.get_doc(doc.doctype, doc.name)  # as it was before this action
	if saved.get(field) and any(t["next_state"] == doc.get(field) for t in get_transitions(saved, workflow)):
		return
	frappe.throw(
		_("{0} can only be submitted or cancelled with the actions of its approval workflow (now: {1}).").format(
			frappe.bold(doc.name), frappe.bold(_(saved.get(field) or "Draft"))
		),
		title=_("Use the Workflow Action"),
	)
