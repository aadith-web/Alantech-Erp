"""Approval Request: one common log of every approval step, for every approval flow.

on_update (all doctypes, hooks.py "*") opens a Pending request when a document enters a pending
state of an enabled Approval Flow, and closes it on the next state change (Approved, Rejected).
A change of approver (change_approver, leave cover) closes the request as Reassigned and opens
a new one for the new approver, so the log shows who acted and who covered for whom.
"""

import frappe
from frappe.utils import flt, now_datetime

from alantech_erp.sales.approval_routing import active_delegate, flows, step_for

DOCTYPE = "Approval Request"


def _flow_doctypes():
	"""Doctypes with an enabled Approval Flow (cached for the request)."""
	cache = getattr(frappe.local, "alt_flow_doctypes", None)
	if cache is None:
		# during migrate the doctype (and its table) can be missing: nothing is a flow yet
		if not frappe.db.table_exists("Approval Flow"):
			return set()
		cache = set(frappe.get_all("Approval Flow", filters={"enabled": 1}, pluck="name"))
		setattr(frappe.local, "alt_flow_doctypes", cache)
	return cache


def on_update(doc, method=None):
	if doc.doctype == DOCTYPE or doc.doctype not in _flow_doctypes():
		return
	before = doc.get_doc_before_save()
	old = before.get("workflow_state") if before else None
	new = doc.get("workflow_state")
	if before and old == new:
		return  # approver changes go through record_reassignment
	if old and step_for(doc.doctype, old):
		close_open(doc, "Rejected" if new == "Rejected" else "Approved")
	if new and step_for(doc.doctype, new):
		open_request(doc)


def open_request(doc):
	step = step_for(doc.doctype, doc.workflow_state)
	picked = doc.get(step["picked"]) if step.get("picked") else None
	acting = doc.get(step["acting"]) if step.get("acting") else None
	delegated = bool(acting and picked and acting != picked)
	level = str(step.get("level") or "Level 1").split()[-1]
	frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"document_type": doc.doctype,
			"document_name": doc.name,
			"amount": flt(doc.get("base_grand_total")),
			"workflow_state": doc.workflow_state,
			"step_no": int(level) if level.isdigit() else 1,
			"approver_role": step["role"],
			"status": "Pending",
			"approver": acting,
			"picked_approver": picked,
			"delegated": 1 if delegated else 0,
			"delegation": active_delegate(picked, doc.doctype, step["role"]) if delegated else None,
			"requested_on": now_datetime(),
		}
	).insert(ignore_permissions=True)


def close_open(doc, outcome, remarks=None):
	if outcome == "Rejected" and not remarks:
		remarks = doc.get("alt_rejection_remarks")
	for name in frappe.get_all(
		DOCTYPE,
		filters={"document_type": doc.doctype, "document_name": doc.name, "status": "Pending"},
		pluck="name",
	):
		frappe.db.set_value(
			DOCTYPE,
			name,
			{
				"status": outcome,
				"acted_on": now_datetime(),
				"acted_by": frappe.session.user,
				"remarks": remarks or None,
			},
			update_modified=False,
		)


def record_reassignment(doctype, name, reason):
	"""After the approver of a pending document changed: close the old request, open the new one."""
	doc = frappe.get_doc(doctype, name)
	close_open(doc, "Reassigned", remarks=reason)
	if step_for(doctype, doc.workflow_state):
		open_request(doc)


def backfill_open_requests():
	"""Migrate: open a request for every pending document that has none yet (safe to re-run)."""
	for doctype, states in flows().items():
		if doctype == DOCTYPE or not frappe.db.exists("DocType", doctype):
			continue
		names = frappe.get_all(
			doctype,
			filters={"workflow_state": ["in", list(states)], "docstatus": 0},
			pluck="name",
		)
		for name in names:
			if not frappe.db.exists(DOCTYPE, {"document_type": doctype, "document_name": name, "status": "Pending"}):
				open_request(frappe.get_doc(doctype, name))
	frappe.db.commit()
