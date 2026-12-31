"""Quotation doc_events for the two-level approval flow (see alantech_erp/sales/__init__.py).

The approvers come from the Sales Person tree of the quotation's creator (sales/hierarchy.py) and
are stored on the quotation (alt_level_1_user / alt_level_2_user) when it is saved as a draft and
when it is (re)submitted for approval; the workflow transitions only show for them.

Approve asks for optional remarks (set_approval_remarks, before the workflow action). Approved is
still a draft: only the owner can edit it, to apply those remarks, and the items, prices,
discounts and taxes stay as approved (check_approved_changes). Send to Client emails and submits it
(sales/quotation_email.py).
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, get_link_to_form, now_datetime, nowdate

from alantech_erp.alantech.email_design import wrap

from alantech_erp.sales import (
	APPROVAL_REMARKS_FIELDS,
	APPROVE_ACTION,
	APPROVE_ALL_ACTION,
	APPROVED,
	CLIENT_APPROVED,
	CLIENT_REJECTED_ACTION,
	DRAFT,
	LEVEL_1,
	LOCKED_STATES,
	LOST,
	LOST_AS_FIELD,
	LOST_STAGES,
	PENDING_MANAGER,
	PENDING_STATES,
	REJECT_ACTION,
	REJECTED,
	REVISION_REQUESTED,
	STAGE_COMPETITION,
	STAGE_REVISION,
	workflow_is_active,
)


def validate(doc, method=None):
	if doc.get("quotation_to") == "Prospect":
		frappe.throw(
			_("Prospects are not used. Quote a Customer (or a Lead that will be converted to a Customer)."),
			title=_("Prospect Not Used"),
		)
	keep_deal_on_revision(doc)
	validate_estimation(doc)
	from alantech_erp.sales.deal_flow import link_quotation

	link_quotation(doc)
	link_technical_offer(doc)
	check_estimation_price(doc)
	track_approval(doc)


# --------------------------------------------------------------------------- approvers (hierarchy)
def assign_approvers(doc):
	"""Level 1: the Sales Manager picked on the quotation (or their delegate while on leave).
	Levels 2 and 3 are picked in the approval popups (roles of the workflow's Approval Steps).

	The picker is pre-filled with the creator's tree manager when it is empty (sales/approval_routing.py).
	A Sales Manager's own quotation goes to another Sales Manager: pre-filled when there is only one other,
	else picked in the popup.
	"""
	from alantech_erp.sales.approval_routing import other_approver, route_picked, step_for
	from alantech_erp.sales.hierarchy import approvers_for, sales_person_of_user

	owner = doc.owner or frappe.session.user
	person = sales_person_of_user(owner)
	doc.alt_sales_person = person.name if person else None
	tree_level_1, _tree_level_2 = approvers_for(owner)
	step = step_for("Quotation", "Pending Manager Approval")
	role = (step or {}).get("role")
	if doc.get("alt_sales_manager") == owner:  # e.g. a manager's copy of a quotation they approved
		doc.alt_sales_manager = None
	if not doc.get("alt_sales_manager"):
		by_approver = role and role in frappe.get_roles(owner)
		doc.alt_sales_manager = other_approver(role, owner) if by_approver else tree_level_1
	doc.alt_level_1_user = route_picked(doc, step)


def check_approver(doc, field, level):
	"""Only the approver named on the quotation may act at that level (System Manager excepted)."""
	expected = doc.get(field) if field else None
	user = frappe.session.user
	if user == doc.owner and user != "Administrator":  # no self-approval, even when no approver is named
		frappe.throw(
			_("You made this quotation, so another approver must act on it."),
			frappe.PermissionError,
			title=_("Not Allowed"),
		)
	if not expected or user == expected or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return
	frappe.throw(
		_("{0} approval of this quotation is for {1} (the creator's line in the Sales Person tree).").format(
			_(level), frappe.bold(frappe.utils.get_fullname(expected))
		),
		frappe.PermissionError,
		title=_("Not the Approver"),
	)


# --------------------------------------------------------------------------- approval levels
def track_approval(doc):
	"""Keep the approval band current and record who approved / rejected at each level.

	The band (the workflow's Approval Steps by grand total) decides the steps; the workflow's Approve
	transitions check it. Runs in validate, so it covers the workflow buttons as well as API / import saves.
	"""
	from alantech_erp.sales.approval_routing import note_routing, route_picked, step_for, validate_picked
	from alantech_erp.setup.approval_workflow import set_band

	if not workflow_is_active():
		return

	before = doc.get_doc_before_save()
	old = before.get("workflow_state") if before else None
	new = doc.get("workflow_state")
	user = frappe.session.user

	if old == new or not before:  # plain save / new quotation
		if new in PENDING_STATES and before and flt(before.base_grand_total) != flt(doc.base_grand_total):
			frappe.throw(
				_("An approver has already started on this quotation. To change prices, {0} it with remarks so the salesperson can revise it.").format(
					frappe.bold(_(REJECT_ACTION))
				),
				title=_("Quotation Locked"),
			)
		if new == APPROVED and before and doc.docstatus == 0:
			check_approved_changes(doc, before)
		if doc.docstatus == 0 and new in (None, "", DRAFT, REJECTED):
			assign_approvers(doc)
		if doc.docstatus == 0 and new not in PENDING_STATES:
			set_band(doc)
		return

	if old in PENDING_STATES:
		step = step_for("Quotation", old)
		if for_all_levels(doc, old, new):
			check_approver(doc, None, step["level"])  # not their own quotation
			if new == APPROVED:
				_record_all_levels(doc, step["level"], user)
		else:
			check_approver(doc, step.get("acting"), step["level"])
		if (new == APPROVED or new in PENDING_STATES) and not for_all_levels(doc, old, new):
			_record_approval(doc, step["level"], user)

	if new == REJECTED:
		if not cstr(doc.get("alt_rejection_remarks")).strip():
			frappe.throw(
				_("Enter the reason for rejection so the salesperson knows what to change."),
				title=_("Remarks Required"),
			)
		doc.alt_rejected_by = user
		for level in range(1, MAX_LEVELS + 1):
			for field in (f"alt_level_{level}_approver", f"alt_level_{level}_approved_on"):
				if doc.meta.has_field(field):
					doc.set(field, None)
		for field in APPROVAL_REMARKS_FIELDS.values():
			if doc.meta.has_field(field):
				doc.set(field, None)

	if new == PENDING_MANAGER:
		# (re)submitted for approval: the Sales Manager picked now, the band from the current total;
		# the last rejection stays in the timeline
		if doc.quotation_to != "Customer":
			frappe.throw(
				_("Convert Lead {0} to a Customer (Company or Individual) before the quotation goes for approval.").format(
					frappe.bold(doc.party_name)
				),
				title=_("Customer Required"),
			)
		# Local customers: GSTIN and an address with it (sales/customer.py)
		from alantech_erp.sales.customer import check_tax_details

		check_tax_details(doc.party_name, doc.get("customer_address"), _("the quotation goes for approval"))
		step = step_for("Quotation", "Pending Manager Approval")
		validate_picked(doc, step)  # the salesperson picks the Sales Manager (any in the company)
		assign_approvers(doc)
		note_routing(doc, step)  # timeline note when the picked manager is on leave
		set_band(doc)
		doc.alt_rejection_remarks = None
		doc.alt_rejected_by = None
	elif new in PENDING_STATES:
		# next level: the approver picked in the popup, or the person they delegated to
		step = step_for("Quotation", new)
		if step and step.get("picked"):
			validate_picked(doc, step)
			doc.set(step["acting"], route_picked(doc, step))
			note_routing(doc, step)


def for_all_levels(doc, old, new):
	"""The user approves for every level, or rejects, by the workflow's All Levels Approved By (Role).
	The approver of the step approving the last level is an ordinary approval."""
	from alantech_erp.sales.approval_routing import step_for
	from alantech_erp.setup.approval_workflow import is_full_approver

	if new not in (APPROVED, REJECTED) or not is_full_approver("Quotation"):
		return False
	step = step_for("Quotation", old) or {}
	acting = doc.get(step["acting"]) if step.get("acting") else None
	last = new == REJECTED or _levels_from(doc, step.get("level")) == [_number(step.get("level"))]
	return not (acting == frappe.session.user and last)


def _number(level):
	return int(str(level or LEVEL_1).split()[-1])


def _levels_from(doc, level):
	"""The levels this quotation still needs, from `level` on."""
	from alantech_erp.setup.approval_workflow import BAND_FIELD, band_steps, flow_rows

	bands = dict(band_steps(flow_rows("Quotation")))
	steps = bands.get(cint(doc.get(BAND_FIELD))) or []
	return sorted({cint(s["step_no"]) for s in steps if cint(s["step_no"]) >= _number(level)}) or [_number(level)]


def _record_all_levels(doc, level, user):
	for number in _levels_from(doc, level):
		if doc.meta.has_field(f"alt_level_{number}_approver"):
			doc.set(f"alt_level_{number}_approver", user)
			doc.set(f"alt_level_{number}_approved_on", now_datetime())


MAX_LEVELS = 3  # approval levels with an approver field on the quotation (alt_level_N_user)


def _record_approval(doc, level, user):
	"""Record who approved `level`; the same person cannot approve two levels of one quotation."""
	number = int(level.split()[-1])
	for earlier in range(1, number):
		if doc.get(f"alt_level_{earlier}_approver") == user:
			frappe.throw(
				_("You approved this quotation at Level {0}. A later level must come from another approver.").format(
					earlier
				),
				title=_("Second Approver Required"),
			)
	doc.set(f"alt_level_{number}_approver", user)
	doc.set(f"alt_level_{number}_approved_on", now_datetime())


# --------------------------------------------------------------------------- approved, not yet sent
def _price_signature(doc):
	"""What the approver approved: customer, currency, items, discounts, taxes and totals."""
	precision = 6

	def num(value):
		return round(flt(value), precision)

	return (
		doc.get("quotation_to"),
		doc.get("party_name"),
		doc.get("currency"),
		num(doc.get("conversion_rate")),
		doc.get("selling_price_list"),
		doc.get("taxes_and_charges"),
		doc.get("apply_discount_on"),
		num(doc.get("additional_discount_percentage")),
		num(doc.get("discount_amount")),
		num(doc.get("grand_total")),
		num(doc.get("base_grand_total")),
		tuple(
			(row.item_code, row.get("uom"), num(row.qty), num(row.rate), num(row.get("discount_percentage")))
			for row in doc.get("items") or []
		),
		tuple(
			(row.charge_type, row.account_head, num(row.rate), num(row.tax_amount))
			for row in doc.get("taxes") or []
		),
	)


def can_edit_approved(doc, user=None):
	user = user or frappe.session.user
	return user == doc.owner or user == "Administrator" or "System Manager" in frappe.get_roles(user)


def check_approved_changes(doc, before):
	"""Approved, not yet sent: only the owner edits it (to apply the approver's remarks), and the
	approved items, prices, discounts and taxes cannot change."""
	if not can_edit_approved(doc):
		frappe.throw(
			_("Only {0}, who made this quotation, can change it before it is sent to the client.").format(
				frappe.bold(frappe.utils.get_fullname(doc.owner))
			),
			frappe.PermissionError,
			title=_("Not Allowed"),
		)
	if _price_signature(before) != _price_signature(doc):
		frappe.throw(
			_("This quotation is {0}: its customer, items, prices, discounts and taxes are fixed. Other details (validity, terms, contact, notes) can still be changed. To change prices, ask the approver to {1} it so you can revise and resubmit.").format(
				frappe.bold(_(APPROVED)), frappe.bold(_(REJECT_ACTION))
			),
			title=_("Approved Prices Fixed"),
		)


@frappe.whitelist(methods=["POST"])
def set_approval_remarks(name, remarks=None):
	"""Called by the Approve button just before the workflow action: the approver's remarks (changes
	the salesperson must make before sending) for the level being approved."""
	from frappe.model.workflow import get_transitions

	from alantech_erp.sales.approval_routing import step_for

	doc = frappe.get_doc("Quotation", name)
	actions = {t.action for t in get_transitions(doc)}
	if not actions & {APPROVE_ACTION, APPROVE_ALL_ACTION}:
		frappe.throw(_("You cannot approve this quotation in its current state."), frappe.PermissionError)
	step = step_for("Quotation", doc.get("workflow_state"))
	if not step:
		frappe.throw(_("You cannot approve this quotation in its current state."), frappe.PermissionError)
	# checked again when the action itself is saved (track_approval)
	check_approver(doc, None if APPROVE_ALL_ACTION in actions else step.get("acting"), step["level"])
	field = APPROVAL_REMARKS_FIELDS[step["level"]]
	if doc.meta.has_field(field):
		doc.db_set(field, cstr(remarks).strip() or None, update_modified=False)


def approval_remarks_text(doc, html=True):
	"""The approvers' remarks, level by level ("" when none)."""
	esc = frappe.utils.escape_html if html else (lambda v: v)
	parts = []
	for level, field in APPROVAL_REMARKS_FIELDS.items():
		remarks = cstr(doc.get(field)).strip()
		if remarks:
			parts.append(f"{_(level)}: {esc(remarks)}")
	return ("<br>" if html else "\n").join(parts)


@frappe.whitelist(methods=["POST"])
def set_rejection_remarks(name, remarks):
	"""Called by the Reject button just before the workflow action (apply_workflow reloads the doc from the DB)."""
	from frappe.model.workflow import get_transitions

	remarks = cstr(remarks).strip()
	if not remarks:
		frappe.throw(_("Enter the reason for rejection."), title=_("Remarks Required"))

	doc = frappe.get_doc("Quotation", name)
	if not any(t.action == REJECT_ACTION for t in get_transitions(doc)):
		frappe.throw(_("You cannot reject this quotation in its current state."), frappe.PermissionError)

	doc.db_set("alt_rejection_remarks", remarks, update_modified=False)


@frappe.whitelist(methods=["POST"])
def set_client_rejection(name: str, lost_as: str, competitor: str | None = None, reason: str | None = None):
	"""Called by Client Rejected just before the workflow action: how the quotation was lost, which is the
	Sales Stage its Deal gets (sales/deal.py lost_stage_of)."""
	from frappe.model.workflow import get_transitions

	if lost_as not in LOST_STAGES:
		frappe.throw(_("Pick one of: {0}.").format(", ".join(_(s) for s in LOST_STAGES)))
	doc = frappe.get_doc("Quotation", name)
	if not any(t.action == CLIENT_REJECTED_ACTION for t in get_transitions(doc)):
		frappe.throw(_("You cannot record the client's decision on this quotation now."), frappe.PermissionError)
	values = {LOST_AS_FIELD: lost_as}
	if cstr(reason).strip():
		values["order_lost_reason"] = cstr(reason).strip()
	doc.db_set(values, update_modified=False)
	if competitor and lost_as == STAGE_COMPETITION and competitor not in [c.competitor for c in doc.competitors]:
		doc.append("competitors", {"competitor": competitor}).db_insert()


def _level_of(state):
	""""Level n" of a pending state from the workflow's Approval Steps ("" when the state is not an approval step)."""
	from alantech_erp.sales.approval_routing import step_for

	step = step_for("Quotation", state) if state in PENDING_STATES else None
	return step["level"] if step else ""


def on_change(doc, method=None):
	"""Tell the next approver and the salesperson what happened; keep the Deal's amount current.

	Approvers also get the workflow's own Workflow Action entry and email.
	"""
	from alantech_erp.sales.approval_routing import step_for

	sync_deal(doc)
	if not workflow_is_active():
		return
	before = doc.get_doc_before_save()
	old = before.get("workflow_state") if before else None
	new = doc.get("workflow_state")
	if not old or old == new:
		return

	actor = frappe.utils.get_fullname(frappe.session.user)
	if new == CLIENT_APPROVED:
		qualify_lead(doc)
	if new == PENDING_MANAGER:
		_notify(
			doc.get("alt_level_1_user"),
			doc,
			# another text than the first time: the same one within 10 minutes is taken for a duplicate and
			# not sent (setup/notification_routing.py)
			(
				_("Quotation {0} was changed by {1} and is waiting for your approval again")
				if old == REJECTED
				else _("Quotation {0} from {1} is waiting for your approval")
			).format(doc.name, actor),
			_("{0} for {1}: {2}").format(doc.name, doc.customer_name or doc.party_name, doc.get_formatted("grand_total")),
		)
	elif new == REJECTED:
		doc.add_comment("Comment", _("Rejected: {0}").format(frappe.utils.escape_html(doc.alt_rejection_remarks)))
		_notify(
			doc.owner,
			doc,
			_("Quotation {0} was rejected by {1}").format(doc.name, actor),
			_("Reason: {0}<br><br>Make the changes and use <b>Resubmit</b> to send it for approval again.").format(
				frappe.utils.escape_html(doc.alt_rejection_remarks)
			),
		)
	elif new in PENDING_STATES:
		# approved at the previous level, now waiting for the next one
		previous = _level_of(old)
		step = step_for("Quotation", new)
		remarks = _remarks_comment(doc, previous, actor) if previous else ""
		acting = doc.get(step["acting"]) if step.get("acting") else None
		_notify(
			doc.owner,
			doc,
			_("Quotation {0} approved by {1} ({2})").format(doc.name, actor, _(previous)),
			_("It is now waiting for {0} ({1}).").format(frappe.utils.get_fullname(acting) or _(step["role"]), _(step["level"]))
			+ remarks,
		)
		_notify(
			acting,
			doc,
			_("Quotation {0} is waiting for your {1} approval").format(doc.name, _(step["level"])),
			_("Approved before by {0}. {1} for {2}: {3}").format(
				actor, doc.name, doc.customer_name or doc.party_name, doc.get_formatted("grand_total")
			)
			+ remarks,
		)
	elif new == APPROVED:
		level = _level_of(old) or LEVEL_1
		_remarks_comment(doc, level, actor, all_levels=for_all_levels(doc, old, new))
		remarks = approval_remarks_text(doc)
		_notify(
			doc.owner,
			doc,
			_("Quotation {0} approved by {1}").format(doc.name, actor),
			(
				_("Approver remarks:<br>{0}<br><br>Make these changes (items and prices are fixed), then use <b>Send to Client</b> to email it.").format(remarks)
				if remarks
				else _("It is ready to send to the client. Use <b>Send to Client</b> to email it.")
			),
		)


def _remarks_comment(doc, level, actor, all_levels=False):
	"""Timeline comment for an approval: who approved at `level`, and their remarks.

	Returns the remarks (HTML) for the notification ("" when there are none)."""
	remarks = cstr(doc.get(APPROVAL_REMARKS_FIELDS[level])).strip()
	content = _("Approved ({0}) by {1}").format(_("All Levels") if all_levels else _(level), actor)
	if remarks:
		content += ". " + _("Remarks: {0}").format(frappe.utils.escape_html(remarks))
	doc.add_comment("Comment", content)
	return "<br><br>" + _("Remarks: {0}").format(frappe.utils.escape_html(remarks)) if remarks else ""


def _notify(user, doc, subject, message):
	if not user or user in ("Administrator", "Guest") or user == frappe.session.user:
		return
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	enqueue_create_notification(
		user,
		{
			"type": "Alert",
			"document_type": doc.doctype,
			"document_name": doc.name,
			"subject": subject,
			"email_content": message,
			"from_user": frappe.session.user,
		},
	)
	email = frappe.db.get_value("User", {"name": user, "enabled": 1}, "email")
	# no outgoing Email Account on this site: the in-app notification above still goes out
	outgoing = frappe.db.exists("Email Account", {"enable_outgoing": 1})
	if email and outgoing:
		frappe.sendmail(
			recipients=[email],
			subject=frappe.utils.strip_html(subject),
			message=wrap(f"<p>{subject}</p><p>{message}</p><p>{get_link_to_form(doc.doctype, doc.name)}</p>"),
			reference_doctype=doc.doctype,
			reference_name=doc.name,
		)


# --------------------------------------------------------------------------- Deal (Opportunity)
def keep_deal_on_revision(doc):
	"""An amended (revised) quotation stays on the Deal of the version it replaces."""
	if doc.docstatus == 0 and not doc.opportunity and doc.amended_from:
		doc.opportunity = frappe.db.get_value("Quotation", doc.amended_from, "opportunity")


def qualify_lead(doc):
	"""The client accepted the quotation: its customer's Lead is Qualified, by the quotation's creator
	(its owner), on the date of the acceptance."""
	if doc.get("quotation_to") != "Customer" or not doc.get("party_name"):
		return
	lead = frappe.db.get_value("Customer", doc.party_name, "lead_name")
	if not lead or not frappe.db.exists("Lead", lead):
		return
	frappe.db.set_value(
		"Lead",
		lead,
		{"qualification_status": "Qualified", "qualified_by": doc.owner, "qualified_on": nowdate()},
	)
	frappe.get_doc("Lead", lead).add_comment(
		"Info",
		_("Qualified: quotation {0} accepted by the client; qualified by {1}.").format(
			get_link_to_form("Quotation", doc.name), doc.owner
		),
	)


def sync_deal(doc):
	"""Deal amount = value of its current quotation (a revised quotation updates it), and its
	Sales Stage follows the quotation's state (sales/deal.py sales_stage_for)."""
	if not doc.opportunity or not frappe.get_meta("Opportunity").has_field("alt_quotation"):
		return
	from alantech_erp.sales.deal import awaits_revision, keeps_stage, sales_stage_for, stage_exists

	deal = frappe.db.get_value(
		"Opportunity",
		doc.opportunity,
		["name", "opportunity_amount", "alt_quotation", "status", "sales_stage"],
		as_dict=True,
	)
	if not deal or deal.status == "Closed":
		return
	from alantech_erp.sales.deal_flow import clear_lost, is_old_quotation, reopens

	if is_old_quotation(doc, deal):
		return

	values = {}
	stage = sales_stage_for(doc)
	again = reopens(doc, deal)
	if again:
		clear_lost(deal.name, doc.name)
	if stage_exists(stage) and deal.sales_stage != stage and (again or not keeps_stage(stage, deal)):
		values["sales_stage"] = stage

	# a cancelled version (revision requested) or a lost deal only moves the stage
	if doc.docstatus != 2 and (again or deal.status != "Lost" or awaits_revision(deal)):
		if flt(deal.opportunity_amount) != flt(doc.grand_total):
			values["opportunity_amount"] = doc.grand_total
			values["base_opportunity_amount"] = doc.base_grand_total
		if deal.alt_quotation != doc.name:
			values["alt_quotation"] = doc.name
	if values.get("sales_stage"):
		values["alt_deal_stage"] = values["sales_stage"]  # the Kanban copy (sales/deal.py)
		from alantech_erp.sales.deal import status_for

		values["status"] = status_for(values["sales_stage"], doc.name) or deal.status
		# db.set_value skips the Opportunity validate: move the forecast category / probability too
		from alantech_erp.sales.forecast import stage_values

		won = frappe.get_meta("Opportunity").has_field("alt_won_date") and frappe.db.get_value(
			"Opportunity", doc.opportunity, "alt_won_date"
		)
		reopened = deal.status == "Lost" and values["status"] != "Lost"
		if reopened:
			values["lost_on"] = None
		values.update(stage_values(values["sales_stage"], None if reopened else deal.status, won=bool(won)))
	elif stage == STAGE_REVISION and deal.sales_stage == stage and deal.status == "Open":
		# ERPNext opens the Deal again after its quotation is cancelled for the revision
		from alantech_erp.sales.deal import status_for

		if status_for(stage) != deal.status:
			values["status"] = status_for(stage)
	_expected_turnover(doc.opportunity, values)
	if values:
		from alantech_erp.setup.change_log import set_value

		set_value("Opportunity", doc.opportunity, values, via=("Quotation", doc.name))


def _expected_turnover(deal, values):
	"""Amount x Probability of a Deal with a quotation, kept with the values set past its save (setup/zoho_deal.py)."""
	from alantech_erp.setup.zoho_deal import EXPECTED, expected

	if not frappe.get_meta("Opportunity").has_field(EXPECTED):
		return
	row = frappe.db.get_value("Opportunity", deal, ["opportunity_amount", "probability", EXPECTED], as_dict=True)
	amount = expected({**row, **values})
	if amount != flt(row[EXPECTED], 2):
		values[EXPECTED] = amount


def validate_estimation(doc):
	"""The Estimation is optional; a linked one must be submitted and for the same Customer."""
	if doc.docstatus != 0 or not doc.get("alt_estimation"):
		return
	est = frappe.db.get_value("Estimation", doc.alt_estimation, ["docstatus", "customer"], as_dict=True)
	if not est or est.docstatus != 1:
		frappe.throw(
			_("Estimation {0} must be submitted before it can be quoted.").format(
				get_link_to_form("Estimation", doc.alt_estimation)
			),
			title=_("Estimation Not Submitted"),
		)
	if doc.quotation_to != "Customer" or doc.party_name != est.customer:
		frappe.throw(
			_("Estimation {0} is for Customer {1}, not {2}.").format(
				frappe.bold(doc.alt_estimation), frappe.bold(est.customer), frappe.bold(doc.party_name)
			),
			title=_("Wrong Estimation"),
		)


def check_estimation_price(doc):
	"""The quotation against its Estimation, before tax and after discount. Below the Selling Price: a warning on
	save. Below the cost: it cannot be sent for approval (or submitted, where the workflow is off)."""
	if not doc.get("alt_estimation") or doc.docstatus == 2:
		return
	before = doc.get_doc_before_save()
	old = before.get("workflow_state") if before else None
	if workflow_is_active():
		if doc.docstatus != 0 or (doc.get("workflow_state") not in (None, "", DRAFT, REJECTED, PENDING_MANAGER)):
			return  # approved prices are fixed
		sending = doc.get("workflow_state") == PENDING_MANAGER and old != PENDING_MANAGER
		if doc.get("workflow_state") == PENDING_MANAGER and not sending:
			return
	else:
		sending = doc.docstatus == 1

	est = frappe.db.get_value(
		"Estimation", doc.alt_estimation, ["currency", "cost_price", "grand_selling_price", "no_of_trains"], as_dict=True
	)
	if not est:
		return
	quoted, rate = flt(doc.net_total), 1
	if est.currency != doc.currency:
		from erpnext.setup.utils import get_exchange_rate

		rate = flt(get_exchange_rate(est.currency, doc.currency, doc.transaction_date))
		if not rate:
			return  # no exchange rate: cannot be compared
	price = flt(est.grand_selling_price) * rate
	cost = flt(est.cost_price) * max(cint(est.no_of_trains), 1) * rate
	link = get_link_to_form("Estimation", doc.alt_estimation)
	if quoted < cost - 1:
		message = _("The quotation total before tax is below the cost of Estimation {0}.").format(link)
		if sending:
			frappe.throw(
				message + " " + _("Raise the price or reduce the discount before sending it for approval."),
				title=_("Below Cost"),
			)
		frappe.msgprint(message + " " + _("It cannot be sent for approval at this price."), title=_("Below Cost"), indicator="red")
	elif quoted < price - 1 and not sending:
		frappe.msgprint(
			_("The quotation total before tax is {0}, below the estimation price {1} ({2}).").format(
				frappe.bold(frappe.format_value(quoted, {"fieldtype": "Currency"}, currency=doc.currency)),
				frappe.bold(frappe.format_value(price, {"fieldtype": "Currency"}, currency=doc.currency)),
				link,
			),
			title=_("Below Estimation Price"),
			indicator="orange",
		)


ESTIMATIONS_SHOWN = 5


@frappe.whitelist()
def get_estimations(customer: str | None = None, estimation: str | None = None, lead: str | None = None) -> dict:
	"""Shown at the top of the Quotation (public/js/quotation.js): the Estimation it was made from, else the
	customer's latest ones, also those made after the quotation. A quotation to a Lead: those of the Customer
	made from that Lead. can_print: the link opens the print, else the Estimation. The amount is the selling price for all trains, never the cost or the margin.
	Only Estimations this user may open."""
	nothing = {"rows": [], "more": 0, "can_print": False}
	if not frappe.has_permission("Estimation", "read"):
		return nothing
	customers = [customer] if customer else []
	if lead and not customers:
		customers = frappe.get_all("Customer", filters={"lead_name": lead}, pluck="name")
	if not (customers or estimation):
		return nothing
	filters = {"name": estimation} if estimation else {"customer": ["in", customers], "docstatus": ["<", 2]}
	rows = frappe.get_list(
		"Estimation",
		filters=filters,
		fields=["name", "estimation_date", "docstatus", "currency", "grand_selling_price"],
		order_by="estimation_date desc, creation desc",
		limit=0,
	)
	return {
		"rows": rows[:ESTIMATIONS_SHOWN],
		"more": max(len(rows) - ESTIMATIONS_SHOWN, 0),
		"can_print": bool(frappe.has_permission("Estimation", "print")),
	}


def before_update_after_submit(doc, method=None):
	"""Prices approved by the manager cannot change ("Update Items"); revise the quotation instead."""
	if not workflow_is_active() or doc.get("workflow_state") not in LOCKED_STATES:
		return
	before = doc.get_doc_before_save()
	if before and flt(before.grand_total) != flt(doc.grand_total):
		frappe.throw(
			_("This quotation is {0}, so its items and prices cannot change. Use {1} to create a new version for manager approval.").format(
				frappe.bold(_(doc.workflow_state)), frappe.bold(_(REVISION_REQUESTED))
			),
			title=_("Quotation Locked"),
		)


def on_update_after_submit(doc, method=None):
	"""Keep the workflow state and ERPNext's Lost status in step, whichever one was used."""
	if not workflow_is_active():
		return

	if doc.get("workflow_state") == LOST and doc.status != "Lost":
		doc.db_set("status", "Lost")
		doc.update_opportunity("Lost")
		doc.update_lead()
	elif doc.status == "Lost" and doc.get("workflow_state") != LOST:
		# "Set as Lost" button used directly
		doc.db_set("workflow_state", LOST)


def link_technical_offer(doc):
	"""Keep the quotation pointing at the current Technical Offer of its Estimation.

	An amended quotation still carries the cancelled offer of the previous version; move it to the
	newest amendment of that offer.
	"""
	if doc.docstatus != 0:
		return
	name = doc.get("alt_technical_offer")
	if not name:
		if doc.get("alt_estimation"):
			from alantech_erp.alantech.doctype.estimation.estimation import latest_technical_offer

			doc.alt_technical_offer = latest_technical_offer(doc.alt_estimation)
		return

	seen = set()
	while frappe.db.get_value("Technical Offer", name, "docstatus") == 2 and name not in seen:
		seen.add(name)
		newer = frappe.db.get_value("Technical Offer", {"amended_from": name}, "name")
		if not newer:
			break
		name = newer
	doc.alt_technical_offer = name

	offer = frappe.db.get_value("Technical Offer", name, ["estimation", "customer"], as_dict=True) or frappe._dict()
	if offer.customer and doc.quotation_to == "Customer" and offer.customer != doc.party_name:
		frappe.throw(
			_("Technical Offer {0} is for Customer {1}, not {2}.").format(
				frappe.bold(name), frappe.bold(offer.customer), frappe.bold(doc.party_name)
			),
			title=_("Wrong Technical Offer"),
		)
	offer_estimation = offer.estimation
	if doc.get("alt_estimation") and offer_estimation and offer_estimation != doc.alt_estimation:
		frappe.throw(
			_("Technical Offer {0} is for Estimation {1}, not {2}.").format(
				frappe.bold(name), frappe.bold(offer_estimation), frappe.bold(doc.alt_estimation)
			),
			title=_("Wrong Technical Offer"),
		)


def before_submit(doc, method=None):
	"""The client gets the final offer: its Technical Offer must be submitted first."""
	if not doc.get("alt_technical_offer"):
		return
	status = frappe.db.get_value("Technical Offer", doc.alt_technical_offer, "docstatus")
	if status != 1:
		frappe.throw(
			_("Submit Technical Offer {0} before this quotation is sent to the client.").format(
				get_link_to_form("Technical Offer", doc.alt_technical_offer)
			),
			title=_("Technical Offer Not Final"),
		)
