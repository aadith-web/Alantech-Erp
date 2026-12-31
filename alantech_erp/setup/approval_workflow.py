"""Build a Frappe Workflow from its own Approval Steps table (bands by amount, steps by band).

Any transaction (submittable document, supports_steps) can use them: add the steps to its Workflow, under
any name. Each step is open to every holder of its role; the picked approvers of Quotation and Purchase
Order are in the sales / purchase code, so those two keep their own "ALT <DocType> Approval" workflow.
setup/approval_steps.py stores the band on the other documents.

The steps live on the Workflow itself: custom fields `alt_approval_steps` (Approval Flow Step rows)
and `alt_submitter_role`. Saving the workflow rebuilds its states and
transitions from the steps (generate, Workflow before_validate in hooks.py), so a changed step or
limit takes effect on save. sync_workflow does the same on every migrate.

Bands come from the band limits of the step rows (Above / Up To, 0 = no limit).
Band k is the k-th amount range, lowest first: (0, 10000], (10000, 150000], (150000, no limit).
Each band runs the steps whose range covers it, in step order. The document stores its band in
the field `alt_approval_band` (set on save while it is a draft or rejected, sales/purchase code),
and each Approve transition checks that field.

All Levels Approved By (Role) (`alt_full_approver_role`, optional): a user with this role approves a
pending document for every level at once ("Approve All Levels"), or rejects it, whoever the approver of
the step is. Not a document they made. The step approvers can still act as before.

Limits: every band must start at the same pending state, and the Draft/Rejected states belong
to the submitter role. Edit the Approval Steps, not the States / Transitions tables: those are
overwritten (email template and other settings of a state that stays are kept).

Also Submitted By (Role) (`alt_submitter_role_2`, optional): a second role that makes the document, submits it
and goes on with it after approval, only for documents they made themselves (Quotation: Sales User, and Sales
Manager). When the maker holds the approver role too, another user of that role approves
(sales/approval_routing.py).

These workflows are not in fixtures/workflow.json (hooks.py): a fixture is deleted and imported
again on every migrate, which would reset the steps changed on the site.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from alantech_erp.sales import APPROVE_ALL_ACTION

DRAFT = "Draft"
REJECTED = "Rejected"
APPROVED = "Approved"
CLOSED_EDIT_ROLE = "System Manager"  # who may edit an approved (submitted) document
BAND_FIELD = "alt_approval_band"
STEPS_FIELD = "alt_approval_steps"
SUBMITTER_FIELD = "alt_submitter_role"
SUBMITTER_2_FIELD = "alt_submitter_role_2"
FULL_APPROVER_FIELD = "alt_full_approver_role"
STEP_DOCTYPE = "Approval Flow Step"
BUILT_FIELD = "alt_built_from_steps"  # the workflow's states and transitions come from its steps
STATE_FIELD = "workflow_state"
OWN_FLOW = ("Quotation", "Purchase Order")  # approvers are picked on the document (sales / purchase code)

_SHOW_STEPS = (
	"eval:(doc.alt_approval_steps && doc.alt_approval_steps.length)"
	" || (frappe.boot.alt_step_doctypes || []).includes(doc.document_type)"
)

WORKFLOW_FIELDS = {
	"Workflow": [
		{
			"fieldname": "alt_approval_steps_section",
			"label": "Approval Steps",
			"fieldtype": "Section Break",
			"insert_after": "enable_action_confirmation",
			"depends_on": _SHOW_STEPS,
			"description": "The States and Transitions below are built from these steps on every save, so change the steps here and not the tables below.",
		},
		{
			"fieldname": SUBMITTER_FIELD,
			"label": "Submitted By (Role)",
			"fieldtype": "Link",
			"options": "Role",
			"insert_after": "alt_approval_steps_section",
			"description": "Role that submits the document for approval and resubmits it after a rejection",
		},
		{
			"fieldname": SUBMITTER_2_FIELD,
			"label": "Also Submitted By (Role)",
			"fieldtype": "Link",
			"options": "Role",
			"insert_after": SUBMITTER_FIELD,
			"description": "Optional. A second role that can create and submit its own documents. If the same role approves, another user of that role must approve.",
		},
		{
			"fieldname": FULL_APPROVER_FIELD,
			"label": "All Levels Approved By (Role)",
			"fieldtype": "Link",
			"options": "Role",
			"insert_after": SUBMITTER_2_FIELD,
			"description": "Optional. A user with this role can approve all levels at once with \"Approve All Levels\", at any step. Leave empty to need every level.",
		},
		{
			"fieldname": BUILT_FIELD,
			"label": "Built From Approval Steps",
			"fieldtype": "Check",
			"insert_after": STEPS_FIELD,
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": STEPS_FIELD,
			"label": "Approval Steps",
			"fieldtype": "Table",
			"options": STEP_DOCTYPE,
			"insert_after": FULL_APPROVER_FIELD,
			"description": "Amounts are in company currency. Up To 0 means no upper limit. For a document without an amount leave both at 0.",
		},
	],
}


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
				_("No approval step covers amounts above {0}. Check the approval steps.").format(low),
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


def _has_role(role):
	"""Condition: the user holds `role`. The transition's Allowed role says the same for the button; here it
	also keeps Frappe from emailing every holder at each step (it checks the condition as the sender)."""
	return (
		'frappe.db.get_value("Has Role", {"parenttype": "User", "parent": frappe.session.user, "role": '
		+ frappe.as_json(role) + '}, "name")'
	)


def _full_approval(order, role_of, acting_of, role):
	"""Approve All Levels and Reject at every pending state for `role`."""
	out = []
	for state in order:
		out.append({"state": state, "action": APPROVE_ALL_ACTION, "next_state": APPROVED, "allowed": role,
			"self_approval": 0, "condition": _has_role(role)})
		# no second Reject for a user who already has the step's own
		own = _acting_condition(acting_of[state]) or _has_role(role_of[state])
		if acting_of[state] or role_of[state] != role:
			out.append({"state": state, "action": "Reject", "next_state": REJECTED, "allowed": role,
				"self_approval": 0, "condition": f"{_has_role(role)} and not ({own})"})
	return out


def build(rows, submitter_role, approved=None, full_role=None):
	"""(states, transitions) for the workflow. states: (state, doc_status, allow_edit);
	transitions: dicts with state, action, next_state, allowed, self_approval, condition.
	approved: (doc_status, allow_edit) of the Approved state (default: submitted, System Manager).
	full_role: may approve every level at once."""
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
	if full_role:
		transitions += _full_approval(order, role_of, acting_of, full_role)
	transitions.append(
		{"state": REJECTED, "action": "Resubmit", "next_state": first, "allowed": submitter_role,
		 "self_approval": 1, "condition": None}
	)
	return states, transitions


def add_second_submitter(states, transitions, role, second):
	"""What `role` may edit and do, `second` may too, on documents they made. A user with both roles keeps the
	first role's buttons only (no second Submit)."""
	if not second or second == role:
		return states, transitions
	own = f"doc.owner == frappe.session.user and {_has_role(second)} and not {_has_role(role)}"
	all_states, all_transitions = [], []
	for state in states:
		all_states.append(state)
		if state[2] == role:
			all_states.append((state[0], state[1], second))
	for t in transitions:
		all_transitions.append(t)
		if t["allowed"] == role:
			condition = f"{own} and ({t['condition']})" if t.get("condition") else own
			all_transitions.append({**t, "allowed": second, "condition": condition})
	return all_states, all_transitions


# --------------------------------------------------------------------------- steps on the Workflow
def ensure_workflow_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(WORKFLOW_FIELDS, update=True)


def flow_rows(doctype):
	"""Approval steps of the active workflow of `doctype`, in step order."""
	workflow = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1})
	if not workflow:
		return []
	return frappe.get_all(
		STEP_DOCTYPE,
		filters={"parent": workflow, "parenttype": "Workflow"},
		fields=["step_no", "band_from", "band_to", "workflow_state", "approver_role", "picked_field", "acting_field"],
		order_by="step_no asc, idx asc",
	)


def full_approver_role(doctype):
	"""Role that approves every level at once, None when not set."""
	if not frappe.get_meta("Workflow").has_field(FULL_APPROVER_FIELD):
		return None
	return frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, FULL_APPROVER_FIELD) or None


def is_full_approver(doctype, user=None):
	role = full_approver_role(doctype)
	return bool(role) and role in frappe.get_roles(user or frappe.session.user)


def first_state(doctype):
	rows = flow_rows(doctype)
	return rows[0]["workflow_state"] if rows else None


def set_band(doc):
	"""Store the document's band (alt_approval_band) and its top level (alt_approval_level) from the
	approval steps, so the workflow's Approve conditions and the approver popups follow them."""
	rows = flow_rows(doc.doctype)
	if not rows or not doc.meta.has_field(BAND_FIELD):
		return
	number = band_of(rows, doc.get("base_grand_total") or doc.get("grand_total"))
	doc.set(BAND_FIELD, number)
	if doc.meta.has_field("alt_approval_level"):
		top = max(int(s["step_no"]) for s in band_steps(rows)[number - 1][1])
		doc.alt_approval_level = f"Level {top}"


def validate_steps(rows):
	seen = set()
	for row in rows:
		if flt(row.band_to) and flt(row.band_to) <= flt(row.band_from):
			frappe.throw(
				_("Row {0}: Up To must be above Above, or 0 for no limit.").format(row.idx),
				title=_("Invalid Band"),
			)
		key = (cint(row.step_no), flt(row.band_from), flt(row.band_to))
		if key in seen:
			frappe.throw(_("Row {0} repeats a step of the same band.").format(row.idx), title=_("Duplicate Step"))
		seen.add(key)


def _to_build(workflow):
	"""Steps on a new workflow, or added to one that had none, build it; so does every later save."""
	if workflow.is_new():
		return True
	saved = frappe.db.get_value("Workflow", workflow.name, BUILT_FIELD)
	return bool(cint(saved)) or not frappe.db.exists(STEP_DOCTYPE, {"parent": workflow.name, "parenttype": "Workflow"})


def _check_document(workflow, rows):
	from alantech_erp.setup.approval_steps import has_amount, supports_steps

	doctype = workflow.document_type
	title = _("Approval Steps")
	if doctype in OWN_FLOW:
		frappe.throw(
			_("{0} is approved with the workflow {1}. Change the Approval Steps there.").format(
				_(doctype), frappe.bold(workflow_name(doctype))
			),
			title=title,
		)
	if not supports_steps(doctype):
		frappe.throw(
			_("Approval Steps are for transactions that are submitted. For {0}, fill States and Transitions.").format(_(doctype)),
			title=title,
		)
	if workflow.workflow_state_field != STATE_FIELD:
		frappe.throw(_("Workflow State Field must be {0} to use Approval Steps.").format(frappe.bold(STATE_FIELD)), title=title)
	if any(flt(r.band_from) or flt(r.band_to) for r in rows) and not has_amount(doctype):
		frappe.throw(_("{0} has no amount. Leave Above and Up To at 0 in every step.").format(_(doctype)), title=title)
	roles = {}
	for row in rows:
		row.workflow_state = (row.workflow_state or "").strip()
		if row.workflow_state in (DRAFT, REJECTED, APPROVED):
			frappe.throw(
				_("Row {0}: use a name for the waiting state, for example Pending Manager Approval, not {1}.").format(
					row.idx, frappe.bold(row.workflow_state)
				),
				title=title,
			)
		if roles.setdefault(row.workflow_state, row.approver_role) != row.approver_role:
			frappe.throw(
				_("Row {0}: the state {1} already belongs to the role {2}. Give this step its own state.").format(
					row.idx, frappe.bold(row.workflow_state), frappe.bold(roles[row.workflow_state])
				),
				title=title,
			)


def _check_waiting(workflow, states):
	"""Documents in a state that is going away could not be saved any more: finish them first."""
	if frappe.flags.in_migrate or not cint(workflow.is_active) or workflow.is_new():
		return
	field = workflow.workflow_state_field
	gone = {r.state for r in workflow.get("states") or []} - states
	if not gone or not frappe.db.has_column(workflow.document_type, field):
		return
	names = frappe.get_all(
		workflow.document_type, filters={field: ["in", list(gone)], "docstatus": ["<", 2]}, fields=["name", field], limit=5
	)
	if names:
		frappe.throw(
			_("These documents are in a state this change removes. Approve or reject them first: {0}").format(
				", ".join(f"{frappe.bold(n.name)} ({_(n[field])})" for n in names)
			),
			title=_("Documents Waiting"),
		)


@frappe.whitelist()
def preview(doc):
	"""The rows the steps build, for a new workflow on the form: Frappe's form refuses to save empty tables."""
	frappe.has_permission("Workflow", "write", throw=True)
	workflow = frappe.get_doc(frappe.parse_json(doc))
	generate(workflow, preview=True)
	return {
		"states": [{f: r.get(f) for f in ("state", "doc_status", "allow_edit")} for r in workflow.states],
		"transitions": [
			{f: r.get(f) for f in ("state", "action", "next_state", "allowed", "allow_self_approval", "condition")}
			for r in workflow.transitions
		],
	}


def generate(workflow, method=None, preview=False):
	"""Workflow before_validate: rebuild the states and transitions from the approval steps.

	Steps that were already on a workflow with its own states (moved there from the old Approval Flow)
	are used for the approver routing alone, and its states and transitions stay as they are."""
	rows = workflow.get(STEPS_FIELD) or []
	generated = workflow.workflow_name == workflow_name(workflow.document_type)
	built = generated or _to_build(workflow)
	workflow.set(BUILT_FIELD, 1 if rows and built else 0)
	if not rows:
		if generated and cint(workflow.is_active) and not frappe.flags.in_import:
			frappe.throw(_("Add at least one approval step."), title=_("Approval Steps"))
		return
	validate_steps(rows)
	if not built:
		return
	if not generated:
		_check_document(workflow, rows)
	if not workflow.get(SUBMITTER_FIELD):
		frappe.throw(_("Pick the role in Submitted By (Role)."), title=_("Approval Steps"))

	extras = _after_approval(workflow.document_type, workflow.get(SUBMITTER_FIELD))
	plain = [row.as_dict() for row in rows]
	states, transitions = build(plain, workflow.get(SUBMITTER_FIELD), extras.get("approved"), workflow.get(FULL_APPROVER_FIELD))
	states += extras.get("states", [])
	transitions += extras.get("transitions", [])
	states, transitions = add_second_submitter(
		states, transitions, workflow.get(SUBMITTER_FIELD), workflow.get(SUBMITTER_2_FIELD)
	)
	if not preview:
		_check_waiting(workflow, {s[0] for s in states})
	_create_masters(states, transitions)  # in the preview too: the rows link to them when the form is saved

	# rows that stay are reused, so their email template, message and builder position are kept
	old_states = {(row.state, row.allow_edit): row for row in workflow.get("states") or []}
	template = next((r.next_action_email_template for r in old_states.values() if r.next_action_email_template), None)
	old_transitions = {(r.state, r.action, r.next_state, r.allowed): r for r in workflow.get("transitions") or []}

	wanted = {(state, allow_edit) for state, _doc_status, allow_edit in states}
	workflow.set("states", [])
	for state, doc_status, allow_edit in states:
		values = {"state": state, "doc_status": doc_status, "allow_edit": allow_edit or None}
		old = old_states.pop((state, allow_edit), None)
		if not old:  # the state's row when only its role was changed
			key = next((k for k in old_states if k[0] == state and k not in wanted), None)
			old = old_states.pop(key) if key else None
		_put(workflow, "states", old, values, {"next_action_email_template": template})
	workflow.set("transitions", [])
	for t in transitions:
		values = {
			"state": t["state"],
			"action": t["action"],
			"next_state": t["next_state"],
			"allowed": t["allowed"],
			"allow_self_approval": t["self_approval"],
			"condition": t["condition"] or "",
		}
		_put(workflow, "transitions", old_transitions.get((t["state"], t["action"], t["next_state"], t["allowed"])), values)


def _put(workflow, table, old, values, new_values=None):
	if not old:
		workflow.append(table, {**values, **(new_values or {})})
		return
	old.update(values)
	old.idx = len(workflow.get(table)) + 1
	workflow.append(table, old)

def _after_approval(doctype, submitter):
	"""States and transitions after the approval steps, and the Approved state, per document."""
	if doctype == "Quotation":
		from alantech_erp.setup.sales_flow import client_decision

		return client_decision()
	if doctype == "BOM":
		return {
			"approved": ("1", submitter),
			"states": [("Revision Requested", "1", submitter)],
			"transitions": [
				{"state": APPROVED, "action": "Request Revision", "next_state": "Revision Requested",
					"allowed": role, "self_approval": 0, "condition": None}
				for role in ("Purchase Executive", "Purchase Manager")
			],
		}
	if doctype in OWN_FLOW:
		return {}
	# After approval the submitter's side goes on with it (update items, close, cancel), as their rights allow
	return {"approved": ("1", submitter)}

def _create_masters(states, transitions):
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


def new_workflow(doctype):
	workflow = frappe.new_doc("Workflow")
	workflow.update(
		{
			"workflow_name": workflow_name(doctype),
			"document_type": doctype,
			"workflow_state_field": "workflow_state",
			"send_email_alert": 1,
			"is_active": 1,
		}
	)
	return workflow


def sync_workflow(doctype):
	"""Create the workflow of `doctype` with its default steps, or rebuild it from the steps it has.
	Safe to re-run: steps changed on the site are kept, and a workflow switched off stays off."""
	from alantech_erp.sales.approval_routing import DEFAULT_SUBMITTER_2, default_steps

	ensure_workflow_fields()
	name = workflow_name(doctype)
	if frappe.db.exists("Workflow", {"document_type": doctype, "is_active": 1, "name": ["!=", name]}):
		print(f"Skipped {name}: another active workflow exists for {doctype}.")
		return
	if frappe.db.exists("Workflow", name):
		workflow = frappe.get_doc("Workflow", name)
		if not workflow.is_active:
			return
	else:
		workflow = new_workflow(doctype)
	if not workflow.get(STEPS_FIELD):
		submitter, rows = default_steps(doctype)
		workflow.set(SUBMITTER_FIELD, submitter)
		workflow.set(STEPS_FIELD, rows)
	# set once: a role taken out on the site stays out
	flag = f"alt_second_submitter_{frappe.scrub(doctype)}"
	if doctype in DEFAULT_SUBMITTER_2 and (workflow.is_new() or not frappe.db.get_default(flag)):
		if not workflow.get(SUBMITTER_2_FIELD):
			workflow.set(SUBMITTER_2_FIELD, DEFAULT_SUBMITTER_2[doctype])
		frappe.db.set_default(flag, "1")
	workflow.save(ignore_permissions=True)  # generate() builds the states and transitions

def sync_bom_workflow():
	"""after_migrate: BOM approval by the MD, then the Operations Manager."""
	from frappe.permissions import update_permission_property

	from alantech_erp.setup.approval_permissions import _grant, execute as approver_permissions

	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(BOM_FIELDS, update=True)

	sync_workflow("BOM")
	approver_permissions()  # approvers can open the documents they approve
	update_permission_property("BOM", "Operations Manager Approver", 0, "submit", 1)
	# purchase sees BOMs and asks for a revision (needs submit); production only reads
	for role in ("Purchase Executive", "Purchase Manager"):
		_grant("BOM", role, write=1)
		update_permission_property("BOM", role, 0, "submit", 1)
	for role in ("Production Manager", "Production Supervisor"):
		_grant("BOM", role, write=0)



# --------------------------------------------------------------------------- BOM design files and revision
BOM_FIELDS = {
	"BOM": [
		{"fieldname": "alt_design_tab", "label": "Design", "fieldtype": "Tab Break", "insert_after": "amended_from"},
		{"fieldname": "alt_design_files", "label": "3D Designs and Drawings", "fieldtype": "Table",
			"options": "BOM Design File", "insert_after": "alt_design_tab"},
		{"fieldname": "alt_revision_remarks", "label": "Revision Remarks", "fieldtype": "Small Text",
			"insert_after": "alt_design_files", "read_only": 1, "no_copy": 1, "allow_on_submit": 1},
	],
}


def validate_bom_design(doc, method=None):
	for row in doc.get("alt_design_files") or []:
		if not row.design_link and not row.drawing_pdf:
			frappe.throw(_("Row {0}: add a 3D design link or a PDF.").format(row.idx))
		if row.drawing_pdf and not row.drawing_pdf.lower().endswith(".pdf"):
			frappe.throw(_("Row {0}: the drawing must be a PDF file.").format(row.idx))


def validate_revision_remarks(doc, method=None):
	if doc.get("workflow_state") == "Revision Requested" and not doc.get("alt_revision_remarks"):
		frappe.throw(_("Enter the revision remarks."))


@frappe.whitelist(methods=["POST"])
def set_revision_remarks(name, remarks):
	doc = frappe.get_doc("BOM", name)
	doc.check_permission("write")
	remarks = (remarks or "").strip()
	if doc.get("workflow_state") != APPROVED or not remarks:
		frappe.throw(_("Remarks are needed, and only an approved BOM can be revised."))
	doc.db_set("alt_revision_remarks", remarks)
	doc.add_comment("Comment", _("Revision requested: {0}").format(frappe.utils.escape_html(remarks)))