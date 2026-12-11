"""Build a Frappe Workflow from an Approval Flow doctype (bands by amount, steps by band).

Bands come from the band limits of the Approval Flow Step rows (Above / Up To, 0 = no limit).
Band k is the k-th amount range, lowest first: (0, 10000], (10000, 150000], (150000, no limit).
Each band runs the steps whose range covers it, in step order. The document stores its band in
the field `alt_approval_band` (set on save while it is a draft or rejected, sales/purchase code),
and each Approve transition checks that field, so the workflow does not need regenerating when
a band amount changes: sync_workflow runs on every migrate.

Limits: every band must start at the same pending state, and the Draft/Rejected states belong
to the submitter role. The workflow form is overwritten on each migrate, so edit the Approval
Flow doctype instead of the workflow.
"""

import frappe
from frappe import _
from frappe.utils import flt

DRAFT = "Draft"
REJECTED = "Rejected"
APPROVED = "Approved"
CLOSED_EDIT_ROLE = "System Manager"  # who may edit an approved (submitted) document
BAND_FIELD = "alt_approval_band"


def workflow_name(doctype):
	return f"ALT {doctype} Approval"


# --------------------------------------------------------------------------- pure logic (testable)
def segments(rows):
	"""Amount ranges (low, high] between the band limits; high None = no limit."""
	points = {0.0}
	for row in rows:
		points.add(flt(row["band_from"]))
		if flt(row["band_to"]):
			points.add(flt(row["band_to"]))
	points = sorted(points)
	return [(lo, points[i + 1] if i + 1 < len(points) else None) for i, lo in enumerate(points)]


def _covers(row, low, high):
	if flt(row["band_from"]) > low:
		return False
	if not flt(row["band_to"]):
		return True
	return high is not None and high <= flt(row["band_to"])


def band_steps(rows):
	"""[(band no, [steps in order])] for each amount range; ranges with no step are an error."""
	ordered = sorted(rows, key=lambda r: r["step_no"])
	out = []
	for number, (low, high) in enumerate(segments(rows), start=1):
		steps = [r for r in ordered if _covers(r, low, high)]
		if not steps:
			frappe.throw(
				_("No approval step covers amounts above {0}. Check the Approval Flow bands.").format(low),
				title=_("Approval Bands"),
			)
		out.append((number, steps))
	return out


def band_of(rows, amount):
	"""Band number for `amount`: the first band also takes zero and small amounts."""
	amount = flt(amount)
	ranges = segments(rows)
	for number, (low, high) in enumerate(ranges, start=1):
		if (number == 1 or amount > low) and (high is None or amount <= high):
			return number
	return len(ranges)


def _band_condition(bands, acting_field):
	if len(bands) == 1:
		cond = f"doc.{BAND_FIELD} == {bands[0]}"
	else:
		cond = f"doc.{BAND_FIELD} in ({', '.join(str(b) for b in bands)})"
	if acting_field:
		cond += f" and doc.{acting_field} and frappe.session.user == doc.{acting_field}"
	return cond


def _acting_condition(acting_field):
	if not acting_field:
		return None
	return f"doc.{acting_field} and frappe.session.user == doc.{acting_field}"


def build(rows, submitter_role, approved=None):
	"""(states, transitions) for the workflow. states: (state, doc_status, allow_edit);
	transitions: dicts with state, action, next_state, allowed, self_approval, condition.
	approved: (doc_status, allow_edit) of the Approved state (default: submitted, System Manager)."""
	approved_status, approved_edit = approved or ("1", CLOSED_EDIT_ROLE)
	bands = band_steps(rows)
	firsts = {steps[0]["workflow_state"] for _no, steps in bands}
	if len(firsts) > 1:
		frappe.throw(
			_("Every amount band must start with the same pending state (the first approver)."),
			title=_("Approval Bands"),
		)
	first = firsts.pop()

	order, role_of, acting_of, groups = [], {}, {}, {}
	for number, steps in bands:
		for i, step in enumerate(steps):
			state = step["workflow_state"]
			if state not in order:
				order.append(state)
			role_of.setdefault(state, step["approver_role"])
			acting_of.setdefault(state, step.get("acting_field") or None)
			nxt = steps[i + 1]["workflow_state"] if i + 1 < len(steps) else APPROVED
			groups.setdefault((state, nxt), []).append(number)

	# Frappe needs an allow_edit role on every state. While waiting, the step's approver role is
	# the only one that may edit (the picker and the step fields are read-only, see the flow's fields).
	states = [(DRAFT, "0", submitter_role)]
	states += [(state, "0", role_of[state]) for state in order]
	states += [(REJECTED, "0", submitter_role), (APPROVED, approved_status, approved_edit)]

	transitions = [
		{"state": DRAFT, "action": "Submit for Approval", "next_state": first, "allowed": submitter_role,
		 "self_approval": 1, "condition": None},
	]
	for (state, nxt), numbers in groups.items():
		transitions.append(
			{"state": state, "action": "Approve", "next_state": nxt, "allowed": role_of[state],
			 "self_approval": 0, "condition": _band_condition(sorted(numbers), acting_of[state])}
		)
	for state in order:
		transitions.append(
			{"state": state, "action": "Reject", "next_state": REJECTED, "allowed": role_of[state],
			 "self_approval": 0, "condition": _acting_condition(acting_of[state])}
		)
	transitions.append(
		{"state": REJECTED, "action": "Resubmit", "next_state": first, "allowed": submitter_role,
		 "self_approval": 1, "condition": None}
	)
	return states, transitions


# --------------------------------------------------------------------------- from the Approval Flow doctype
def flow_rows(doctype):
	return frappe.get_all(
		"Approval Flow Step",
		filters={"parent": doctype, "parenttype": "Approval Flow"},
		fields=["step_no", "band_from", "band_to", "workflow_state", "approver_role", "picked_field", "acting_field"],
		order_by="step_no asc",
	)


def first_state(doctype):
	rows = flow_rows(doctype)
	return rows[0]["workflow_state"] if rows else None


def set_band(doc):
	"""Store the document's band (alt_approval_band) and its top level (alt_approval_level) from the
	Approval Flow bands, so the workflow's Approve conditions and the approver popups follow them."""
	rows = flow_rows(doc.doctype)
	if not rows or not doc.meta.has_field(BAND_FIELD):
		return
	number = band_of(rows, doc.get("base_grand_total") or doc.get("grand_total"))
	doc.set(BAND_FIELD, number)
	if doc.meta.has_field("alt_approval_level"):
		top = max(int(s["step_no"]) for s in band_steps(rows)[number - 1][1])
		doc.alt_approval_level = f"Level {top}"


def sync_workflow(doctype, approved=None, extra_states=(), extra_transitions=()):
	"""Create or update the workflow of `doctype` from its enabled Approval Flow. Safe to re-run.

	approved: (doc_status, allow_edit) for the Approved state; extra_states / extra_transitions
	add states after approval (e.g. a client decision), transitions as dicts like build() returns."""
	flow = frappe.db.get_value("Approval Flow", doctype, ["enabled", "submitter_role"], as_dict=True)
	if not flow or not flow.enabled:
		return
	states, transitions = build(flow_rows(doctype), flow.submitter_role, approved)
	states = states + list(extra_states)
	transitions = transitions + list(extra_transitions)

	for state, doc_status, _role in states:
		if not frappe.db.exists("Workflow State", state):
			style = {REJECTED: "Danger", APPROVED: "Success"}.get(state, "Warning" if doc_status == "0" and state != DRAFT else "")
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in dict.fromkeys(t["action"] for t in transitions):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	name = workflow_name(doctype)
	if frappe.db.exists("Workflow", {"document_type": doctype, "is_active": 1, "name": ["!=", name]}):
		print(f"Skipped {name}: another active workflow exists for {doctype}.")
		return
	if frappe.db.exists("Workflow", name):
		workflow = frappe.get_doc("Workflow", name)
	else:
		workflow = frappe.new_doc("Workflow")
		workflow.update(
			{
				"workflow_name": name,
				"document_type": doctype,
				"workflow_state_field": "workflow_state",
				"send_email_alert": 1,
			}
		)
	workflow.is_active = 1
	workflow.set("states", [])
	workflow.set("transitions", [])
	for state, doc_status, allow_edit in states:
		workflow.append("states", {"state": state, "doc_status": doc_status, "allow_edit": allow_edit or None})
	for t in transitions:
		workflow.append(
			"transitions",
			{
				"state": t["state"],
				"action": t["action"],
				"next_state": t["next_state"],
				"allowed": t["allowed"],
				"allow_self_approval": t["self_approval"],
				"condition": t["condition"] or "",
			},
		)
	if workflow.is_new():
		workflow.insert(ignore_permissions=True)
	else:
		workflow.save(ignore_permissions=True)
