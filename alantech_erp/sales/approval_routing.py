"""Common approver picker and leave cover for every approval workflow.

Each approval flow is the Approval Steps table of a Workflow: for every pending state it names the
approver role and the fields that hold the picked approver and the user who acts now. Any role can
be used (Sales Manager, Accounts Head, Operations Manager, Store In-Charge, ...), so the same code
serves the sales documents and the purchase documents of the approval matrix.

Picker: where a level has a "picked" field, the user picks the approver of that level from every
enabled user holding the level's role in the company (not only the creator's line).

Leave cover: an Approval Delegation (approver, covered by, from/to dates) sends that approver's
approvals to the cover person for those dates:
  - on every step with a picked approver, one who is away is replaced by the cover person (timeline
    note), except when the cover person made the document or approved an earlier level of it
  - daily, pending documents whose approver starts leave move to the cover person
  - the approver can move one pending document to another user of the same role (change_approver)

The "acting" field always holds the user who acts now, so the workflow conditions, permissions and
notifications keep working unchanged.

To add a document: add Approval Steps to its Workflow (roles, picked/acting fields as custom fields).
"""

import frappe
from frappe import _
from frappe.utils import cstr, getdate, nowdate

DELEGATION_DOCTYPE = "Approval Delegation"

# doctype -> {pending workflow state: {"role", "acting", "picked" (optional), "level"}}
# acting: field with the user who acts now. picked: field with the user picked for this level.
DEFAULT_FLOWS = {  # seed for the workflow's Approval Steps (default_steps); routing reads the workflow
	"Quotation": {
		"Pending Manager Approval": {
			"level": "Level 1",
			"role": "Sales Manager",
			"picked": "alt_sales_manager",
			"acting": "alt_level_1_user",
		},
		"Pending Level 2 Approval": {
			"level": "Level 2",
			"role": "Accounts Manager",
			"picked": "alt_level_2_picked",
			"acting": "alt_level_2_user",
		},
		# above 10,00,000 the Accounts Manager (picked; same field as the Level 2 step, bands never overlap)
		"Pending Finance Approval": {
			"level": "Level 2",
			"role": "Accounts Manager",
			"picked": "alt_level_2_picked",
			"acting": "alt_level_2_user",
		},
		"Pending Managing Director Approval": {
			"level": "Level 3",
			"role": "Managing Director Approver",
			"picked": "alt_level_3_picked",
			"acting": "alt_level_3_user",
		},
	},
	# Purchase Order by band (base grand total): <= 10,000 Operations; up to 1,50,000 + Finance;
	# above 1,50,000 + Managing Director. Operations is picked and has cover; Finance and MD are
	# role steps (any holder of the role acts), so they have no picker.
	"Purchase Order": {
		"Pending Operations Approval": {
			"level": "Level 1",
			"role": "Operations Manager Approver",
			"picked": "alt_ops_manager",
			"acting": "alt_level_1_user",
		},
		"Pending Finance Approval": {"level": "Level 2", "role": "Accounts Manager"},
		"Pending Managing Director Approval": {"level": "Level 3", "role": "Managing Director Approver"},
	},
	# BOM: every BOM needs both, whatever its cost
	"BOM": {
		"Pending MD Approval": {"level": "Level 1", "role": "Managing Director Approver"},
		"Pending Operations Approval": {"level": "Level 2", "role": "Operations Manager Approver"},
	},
}


DEFAULT_SUBMITTER = {"BOM": "Design Engineer", "Purchase Order": "Purchase User", "Quotation": "Sales User"}
DEFAULT_SUBMITTER_2 = {"Quotation": "Sales Manager"}  # makes quotations too; another Sales Manager approves

# Bands (above, up to) per pending state for the seed; 0 = no limit. Purchase Order: approval matrix.
DEFAULT_BANDS = {
	# Quotation: cumulative chain by the approval matrix: under 1,00,000 Sales Manager; 1,00,001 to
	# 10,00,000 also Accounts User; above 10,00,000 also Managing Director (step 2 and 3 are bands).
	"Quotation": {
		"Pending Manager Approval": [(0, 0)],
		"Pending Level 2 Approval": [(100000, 1000000)],
		"Pending Finance Approval": [(1000000, 0)],
		"Pending Managing Director Approval": [(1000000, 0)],
	},
	"Purchase Order": {
		"Pending Finance Approval": [(10000, 0)],
		"Pending Managing Director Approval": [(150000, 0)],
	},
}


def flows():
	"""{doctype: {workflow state: step}} from the Approval Steps of the active workflows."""
	result = {}
	if not frappe.db.table_exists("Approval Flow Step"):  # migrate: the table is not created yet
		return result
	rows = frappe.db.sql(
		"""
		select w.document_type, s.workflow_state, s.step_no, s.approver_role, s.picked_field, s.acting_field
		from `tabApproval Flow Step` s
		join `tabWorkflow` w on w.name = s.parent
		where s.parenttype = 'Workflow' and w.is_active = 1
		order by s.step_no, s.idx
		""",
		as_dict=True,
	)
	for r in rows:
		result.setdefault(r.document_type, {}).setdefault(
			r.workflow_state,
			{
				"level": f"Level {r.step_no}",
				"role": r.approver_role,
				"picked": r.picked_field or None,
				"acting": r.acting_field or None,
			},
		)
	return result


def step_for(doctype, state):
	return (flows().get(doctype) or {}).get(state)


def approval_roles():
	"""Every approver role used by an enabled approval flow."""
	return {step["role"] for states in flows().values() for step in states.values()}


def default_steps(doctype):
	"""(submitter role, approval step rows) a new workflow of `doctype` starts with."""
	bands = DEFAULT_BANDS.get(doctype, {})
	rows = []
	for state, step in DEFAULT_FLOWS[doctype].items():
		for band_from, band_to in bands.get(state, [(0, 0)]):
			rows.append(
				{
					"step_no": int(step["level"].split()[-1]),
					"band_from": band_from,
					"band_to": band_to,
					"workflow_state": state,
					"approver_role": step["role"],
					"picked_field": step.get("picked"),
					"acting_field": step.get("acting"),
				}
			)
	return DEFAULT_SUBMITTER[doctype], rows


# --------------------------------------------------------------------------- who acts today
def active_delegate(user, doctype=None, role=None, on=None):
	"""The cover person for `user` on `on` (default today), for this document type and role, or None."""
	row = active_delegation(user, doctype, role, on)
	return row.delegate if row else None


def active_delegation(user, doctype=None, role=None, on=None):
	"""The Approval Delegation (name, delegate) behind active_delegate, or None.

	A delegation with a document type covers only that type; with a role, only that role. Blank
	means all. The most specific delegation wins. To date blank = until further notice.
	"""
	if not user:
		return None
	on = getdate(on or nowdate())
	rows = frappe.get_all(
		DELEGATION_DOCTYPE,
		filters={"manager": user, "enabled": 1, "from_date": ["<=", on]},
		fields=["name", "delegate", "document_type", "approver_role", "to_date"],
		order_by="modified desc",
	)
	rows.sort(key=lambda r: (not r.document_type, not r.approver_role))  # most specific first
	for row in rows:
		if row.to_date and getdate(row.to_date) < on:
			continue
		if row.document_type and doctype and row.document_type != doctype:
			continue
		if row.approver_role and role and row.approver_role != role:
			continue
		if not frappe.db.get_value("User", row.delegate, "enabled"):
			continue
		if role and role not in frappe.get_roles(row.delegate):  # lost the role after the delegation
			continue
		return row
	return None


def effective_approver(user, doctype=None, role=None):
	"""The user who acts for `user` now: their cover person while covered, else `user`."""
	return active_delegate(user, doctype, role) or user


def other_approver(role, owner):
	"""The only other enabled user with `role`, or None when there are several (the maker picks) or nobody."""
	users = [u for u in _holders(role) if u != owner]
	return users[0] if len(users) == 1 else None


def _holders(role):
	return frappe.db.sql_list(
		"""
		select distinct u.name from `tabUser` u
		join `tabHas Role` hr on hr.parent = u.name and hr.parenttype = 'User' and hr.role = %s
		where u.enabled = 1 and u.user_type = 'System User' and u.name not in ('Administrator', 'Guest')
		""",
		role,
	)


def cover_for(doc, approver, role):
	"""The user who acts for `approver` on this document: their cover person while covered, unless that
	person cannot approve it (made the document, or approved an earlier level of it)."""
	delegate = active_delegate(approver, doc.doctype, role)
	if not delegate:
		return approver
	barred = {doc.owner} | {doc.get(f"alt_level_{level}_approver") for level in (1, 2, 3)}
	return approver if delegate in barred else delegate


def check_candidate(user, role, owner=None, current=None):
	"""Raise unless `user` can approve at a step that needs `role`."""
	if not user or user in ("Administrator", "Guest"):
		frappe.throw(_("Pick the approver."), title=_("Approver Required"))
	if not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("{0} is disabled and cannot approve.").format(frappe.bold(user)), title=_("Not Active"))
	if role not in frappe.get_roles(user):
		frappe.throw(
			_("{0} does not have the {1} role, so cannot approve at this level.").format(
				frappe.bold(frappe.utils.get_fullname(user)), frappe.bold(_(role))
			),
			title=_("Not an Approver"),
		)
	if owner and user == owner:
		frappe.throw(_("The person who made the document cannot approve it."), title=_("Not Allowed"))
	if current and user == current:
		frappe.throw(_("{0} is already the approver.").format(frappe.bold(user)), title=_("No Change"))


# --------------------------------------------------------------------------- picker (called from doctype code)
def validate_picked(doc, step):
	"""The approver picked for this step must hold the step's role (and not be the creator)."""
	picked = step.get("picked")
	if not picked:
		return
	if not doc.get(picked):
		frappe.throw(
			_("Pick the {0} in the {1} field before sending this for approval.").format(
				_(step["role"]), frappe.bold(doc.meta.get_label(picked))
			),
			title=_("Approver Required"),
		)
	check_candidate(doc.get(picked), step["role"], owner=doc.owner)


def route_picked(doc, step):
	"""The user who acts now for the picked approver (their cover person while away), or None."""
	picked = step.get("picked")
	if not picked or not doc.get(picked):
		return None
	return cover_for(doc, doc.get(picked), step.get("role"))


def note_routing(doc, step):
	"""Timeline note when the picked approver's cover is acting."""
	picked = doc.get(step.get("picked") or "")
	acting = doc.get(step["acting"])
	if picked and acting and picked != acting:
		doc.add_comment(
			"Comment",
			_("{0} delegated their approvals. Approval routed to {1}.").format(
				frappe.utils.get_fullname(picked), frappe.utils.get_fullname(acting)
			),
		)
	elif picked and (delegate := active_delegate(picked, doc.doctype, step.get("role"))):
		doc.add_comment(
			"Comment",
			_("{0} delegated their approvals to {1}, who made this document or approved it before. Approval stays with {0}.").format(
				frappe.utils.get_fullname(picked), frappe.utils.get_fullname(delegate)
			),
		)


def _picker_for_action(doc, action):
	"""The step the workflow action moves to, when that step has a picked approver (else None)."""
	from frappe.model.workflow import get_transitions

	next_state = next((t.next_state for t in get_transitions(doc) if t.action == action), None)
	step = step_for(doc.doctype, next_state) if next_state else None
	return step if step and step.get("picked") else None


@frappe.whitelist()
def next_picker(doctype, name, action):
	"""Before a workflow action: the approver to pick in a popup for the step it moves to (None when
	that step has no picker, e.g. a role step like Finance). Same popup for every doctype."""
	doc = frappe.get_doc(doctype, name)
	step = _picker_for_action(doc, action)
	if not step:
		return None
	default = doc.get(step["picked"])
	return {
		"fieldname": step["picked"],
		"label": doc.meta.get_label(step["picked"]),
		"role": step["role"],
		"default": default if default != doc.owner else None,
		"exclude": doc.owner,  # nobody approves their own document
		"another": step["role"] in frappe.get_roles(doc.owner),
	}


@frappe.whitelist(methods=["POST"])
def set_picked_approver(doctype, name, action, user):
	"""Saved from the picker popup just before the workflow action; the action then validates it."""
	doc = frappe.get_doc(doctype, name)
	step = _picker_for_action(doc, action)
	if not step:
		frappe.throw(_("This action does not need an approver to be picked."), title=_("Not Needed"))
	if not frappe.has_permission(doctype, "write", doc):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	check_candidate(user, step["role"], owner=doc.owner)
	doc.db_set(step["picked"], user, update_modified=False)
	return user


# --------------------------------------------------------------------------- change approver
@frappe.whitelist()
def pending_approver(doctype, name):
	"""For the form's Change Approver button: the pending step, the user acting now and the role."""
	doc = frappe.get_doc(doctype, name)
	step = step_for(doctype, doc.get("workflow_state"))
	if not step or not step.get("acting"):  # role steps have no single approver to change
		return None
	return {
		"acting": doc.get(step["acting"]),
		"role": step["role"],
		"level": step.get("level") or step["role"],
		"exclude": doc.owner,
	}


@frappe.whitelist(methods=["POST"])
def change_approver(doctype, name, new_user, reason):
	"""Move one pending document to another user with the step's role (with a reason).

	Allowed for the approver acting now, and for System Manager. Kept in the timeline.
	"""
	from alantech_erp.sales.quotation import _notify

	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Enter the reason for the change."), title=_("Reason Required"))

	doc = frappe.get_doc(doctype, name)
	step = step_for(doctype, doc.get("workflow_state"))
	if not step:
		frappe.throw(_("Only a document waiting for approval can change approver."), title=_("Not Pending"))
	if not step.get("acting"):
		frappe.throw(_("This step is open to every {0}, so there is no approver to change.").format(_(step["role"])), title=_("No Single Approver"))

	current = doc.get(step["acting"])
	user = frappe.session.user
	if user != current and "System Manager" not in frappe.get_roles(user) and user != "Administrator":
		frappe.throw(
			_("Only the current approver ({0}) can change the approver of this document.").format(
				frappe.bold(frappe.utils.get_fullname(current))
			),
			frappe.PermissionError,
			title=_("Not the Approver"),
		)

	check_candidate(new_user, step["role"], owner=doc.owner, current=current)
	acting = cover_for(doc, new_user, step.get("role"))

	if step.get("picked"):
		doc.db_set(step["picked"], new_user, update_modified=False)
	doc.db_set(step["acting"], acting, update_modified=False)

	doc.add_comment(
		"Comment",
		_("Approver changed from {0} to {1} by {2}. Reason: {3}").format(
			frappe.bold(frappe.utils.get_fullname(current)),
			frappe.bold(frappe.utils.get_fullname(acting)),
			frappe.bold(frappe.utils.get_fullname(user)),
			frappe.utils.escape_html(reason),
		),
	)
	_notify(
		acting,
		doc,
		_("{0} {1} is waiting for your approval").format(doctype, doc.name),
		_("The approver was changed by {0}.").format(frappe.utils.get_fullname(user)),
	)
	from alantech_erp.sales.approval_request import record_reassignment

	record_reassignment(doctype, doc.name, reason)
	return {"approver": acting}


# --------------------------------------------------------------------------- daily scheduler
def sync_covers():
	"""Make the acting approver of every pending step match today's cover, both ways.

	A cover that starts moves the step to the cover person; a cover that ends (or changes) gives
	the step back. Runs on every delegation save and in the daily job, so a change takes effect
	straight away on pending documents.
	"""
	from alantech_erp.sales.approval_request import record_reassignment
	from alantech_erp.sales.quotation import _notify

	for doctype, states in flows().items():
		for state, step in states.items():
			picked, acting = step.get("picked"), step.get("acting")
			if not picked or not acting:
				continue
			rows = frappe.get_all(
				doctype,
				filters={"workflow_state": state, "docstatus": 0, picked: ["is", "set"]},
				fields=["name", picked, acting],
			)
			for row in rows:
				approver = row.get(picked)
				if row.get(acting) == approver and not active_delegate(approver, doctype, step.get("role")):
					continue
				doc = frappe.get_doc(doctype, row.name)
				desired = cover_for(doc, approver, step.get("role"))
				if row.get(acting) == desired:
					continue
				frappe.db.set_value(doctype, row.name, acting, desired, update_modified=False)
				if desired != approver:
					reason = _("{0} delegated their approvals").format(frappe.utils.get_fullname(approver))
					note = _("{0}. Approval moved to {1}.").format(reason, frappe.utils.get_fullname(desired))
				else:
					reason = _("Delegation ended")
					note = _("Delegation ended. Approval back to {0}.").format(frappe.utils.get_fullname(desired))
				doc.add_comment("Comment", note)
				record_reassignment(doctype, row.name, reason)
				_notify(desired, doc, _("{0} {1} is waiting for your approval").format(_(doctype), row.name), note)


def sweep_leave_reassignments():
	"""Daily job: same as sync_covers (covers whose dates started or ended)."""
	sync_covers()


# --------------------------------------------------------------------------- link query
@frappe.whitelist()
def approver_query(doctype, txt, searchfield, start, page_len, filters=None):
	"""Link search for approvers: enabled system users holding the role in `filters.role`."""
	role = (filters or {}).get("role")
	exclude = cstr((filters or {}).get("exclude"))  # the maker of the document
	if not role:
		return []
	return frappe.db.sql(
		"""
		select u.name, concat_ws(' ', u.first_name, u.last_name)
		from `tabUser` u
		where u.enabled = 1
			and u.user_type = 'System User'
			and u.name not in ('Administrator', 'Guest')
			and u.name != %(exclude)s
			and exists (select 1 from `tabHas Role` hr where hr.parent = u.name and hr.role = %(role)s)
			and (u.name like %(txt)s or u.first_name like %(txt)s or u.last_name like %(txt)s)
		order by u.first_name, u.last_name
		limit %(start)s, %(page_len)s
		""",
		{
			"role": role,
			"exclude": exclude,
			"txt": f"%{cstr(txt)}%",
			"start": int(start or 0),
			"page_len": int(page_len or 20),
		},
	)
