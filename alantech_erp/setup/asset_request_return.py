"""Employee return requests: HR inspects the asset before approving, and the return is received
with an Employee Asset Handover (ClickUp 14yr2e58th7).

HRMS's Asset Request (Return) let HR approve a return without looking at the asset, and the
approved request made a bare Asset Movement (Receipt), so none of the handover's checks ran: no
Inspected By / Date, no Asset Repair for a damaged asset, the asset never went Out of Order and
could be issued again as if it were good. Now:

- Asset Request gets an Asset Inspection section for returns (custom fields below): Asset
  Condition (Good / Damaged), Damage Details, Inspected By, Inspection Date, Inspection Remarks.
  Only HR (submit right on Asset Request) fills it. Approving a return is refused until the
  Condition is set (and Damage Details when Damaged); Inspected By / Date default to the approver
  and today.
- Create from an approved return (Asset Request form and Employee profile page; both call HRMS's
  make_asset_movement, overridden in hooks.py) opens an Employee Asset Handover (Receipt) for the
  employee and the asset, with the inspection carried over, instead of an Asset Movement. Its
  submit makes the Asset Movement and, for a Damaged asset, the Asset Repair (Pending, Responsible
  Employee), which puts the asset Out of Order and blocks re-issue. A second click opens the same
  handover. Issue requests: setup/asset_request_issue.py.
- The handover keeps the request in its Asset Request field: one handover per request, for the
  same employee and with the request's asset; an asset inspected Damaged cannot be received as Good.
- Employee profile: an approved return is done once its handover is submitted (HRMS looks only for
  an Asset Movement made from the request).

Update (user request, 2026-12-01): a Damaged return goes to Asset Repair when HR approves it, not
when the handover is submitted: on_submit below opens the repair (Asset Request field on it), the
asset is Out of Order at once, and the handover links that repair instead of making a second one.
Cancelling the request removes its draft repair; cancelling the handover keeps it.

Update (ClickUp 14yr2e58tav): approving a return also takes the asset back: the Receipt handover is
made and submitted on approval (receive_on_approval), so the employee's asset list and count drop
at once. Create > Employee Asset Handover on the request then opens that handover.

HRMS itself is not changed.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, flt, get_link_to_form, now_datetime, nowdate

from hrms.hr.doctype.asset_request.asset_request import make_asset_movement as hrms_make_asset_movement
from hrms.hr.page.employee_profile.employee_profile import review_request as hrms_review_request

GOOD, DAMAGED = "Good", "Damaged"


class AssetConditionMissingError(frappe.ValidationError):
	pass


class DamagedReceivedAsGoodError(frappe.ValidationError):
	pass


class ReturnAlreadyReceivedError(frappe.ValidationError):
	pass


HANDOVER = "Employee Asset Handover"
REQUEST = "Asset Request"
RETURN_ONLY = "eval:doc.request_type=='Return'"
MORE_THAN_ONE = "eval:doc.request_type=='Return' && doc.alt_held_qty > 1"
DAMAGED_RETURN = "eval:doc.request_type=='Return' && doc.alt_condition=='Damaged'"
INSPECTION_FIELDS = (
	"alt_condition",
	"alt_damage_details",
	"alt_inspected_by",
	"alt_inspection_date",
	"alt_inspection_remarks",
	"alt_deduction_amount",
)

CUSTOM_FIELDS = {
	REQUEST: [
		# a grouped asset (5 mobiles in one record): part of what the employee holds can come back
		{
			"fieldname": "alt_held_qty",
			"label": "Quantity Held",
			"fieldtype": "Int",
			"insert_after": "asset_name",
			"read_only": 1,
			"depends_on": MORE_THAN_ONE,
			"no_copy": 1,
		},
		{
			"fieldname": "alt_return_qty",
			"label": "Quantity to Return",
			"fieldtype": "Int",
			"insert_after": "alt_held_qty",
			"depends_on": MORE_THAN_ONE,
			"description": "Only some damaged? Return those first, and the others with another request.",
			"no_copy": 1,
		},
		{
			"fieldname": "alt_inspection_section",
			"label": "Asset Inspection",
			"fieldtype": "Section Break",
			"insert_after": "rejection_reason",
			"depends_on": RETURN_ONLY,
			"description": "HR checks the asset's condition before approving the return.",
		},
		{
			"fieldname": "alt_condition",
			"label": "Asset Condition",
			"fieldtype": "Select",
			"options": "\nGood\nDamaged",
			"insert_after": "alt_inspection_section",
			"depends_on": RETURN_ONLY,
			"mandatory_depends_on": "eval:doc.request_type=='Return' && doc.status=='Approved'",
			"in_standard_filter": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "alt_damage_details",
			"label": "Damage Details",
			"fieldtype": "Small Text",
			"insert_after": "alt_condition",
			"depends_on": "eval:doc.request_type=='Return' && doc.alt_condition=='Damaged'",
			"mandatory_depends_on": "eval:doc.request_type=='Return' && doc.alt_condition=='Damaged'",
			"no_copy": 1,
		},
		# the damage's salary deduction was made with the asset's full value, without HR seeing it
		{
			"fieldname": "alt_recover_from_salary",
			"label": "Recover From Salary",
			"fieldtype": "Check",
			"default": "1",
			"insert_after": "alt_damage_details",
			"depends_on": DAMAGED_RETURN,
			"no_copy": 1,
		},
		{
			"fieldname": "alt_deduction_amount",
			"label": "Deduction Amount",
			"fieldtype": "Currency",
			"options": "Company:company:default_currency",
			"insert_after": "alt_recover_from_salary",
			"depends_on": "eval:doc.request_type=='Return' && doc.alt_condition=='Damaged' && doc.alt_recover_from_salary",
			"description": "Filled with the asset's present value. Change it to the repair cost if that is what the employee pays.",
			"no_copy": 1,
		},
		{
			"fieldname": "alt_column_break_inspection",
			"fieldtype": "Column Break",
			"insert_after": "alt_deduction_amount",
		},
		{
			"fieldname": "alt_inspected_by",
			"label": "Inspected By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_column_break_inspection",
			"depends_on": "eval:doc.request_type=='Return' && doc.alt_condition",
			"no_copy": 1,
		},
		{
			"fieldname": "alt_inspection_date",
			"label": "Inspection Date",
			"fieldtype": "Date",
			"insert_after": "alt_inspected_by",
			"depends_on": "eval:doc.request_type=='Return' && doc.alt_condition",
			"no_copy": 1,
		},
		{
			"fieldname": "alt_inspection_remarks",
			"label": "Inspection Remarks",
			"fieldtype": "Small Text",
			"insert_after": "alt_inspection_date",
			"depends_on": "eval:doc.request_type=='Return' && doc.alt_condition",
			"no_copy": 1,
		},
	],
	# the repair opened when a Damaged return is approved (ClickUp 14yr2e58th7)
	"Asset Repair": [
		{
			"fieldname": "alt_asset_request",
			"label": "Asset Request",
			"fieldtype": "Link",
			"options": "Asset Request",
			"read_only": 1,
			"no_copy": 1,
			"depends_on": "alt_asset_request",
			"insert_after": "alt_employee_asset_handover",
		},
	],
}


def execute():
	"""after_migrate (hooks.py). Create-only: fields HR changed in the UI are left as they are."""
	create_custom_fields(CUSTOM_FIELDS, update=False)


# --- Asset Request ---------------------------------------------------------------------
def can_inspect(doc) -> bool:
	return bool(frappe.has_permission(REQUEST, "submit", doc))


def validate(doc, method=None):
	"""doc_events Asset Request validate: the inspection is HR's, and a return is approved only
	once the asset's condition is recorded."""
	if doc.request_type != "Return":
		for field in INSPECTION_FIELDS:
			doc.set(field, None)
		doc.alt_held_qty = doc.alt_return_qty = 0
		return

	set_return_qty(doc)
	if not can_inspect(doc):
		# an employee cannot fill or change the inspection of their own return
		before = doc.get_doc_before_save()
		for field in INSPECTION_FIELDS:
			doc.set(field, before.get(field) if before else None)
		doc.alt_recover_from_salary = before.alt_recover_from_salary if before else 1
		return

	if doc.alt_condition != DAMAGED:
		doc.alt_damage_details = None
		doc.alt_recover_from_salary = 1  # for when it is set to Damaged
	set_deduction(doc)

	if doc.status != "Approved":
		return
	if doc.alt_condition not in (GOOD, DAMAGED):
		message = _("Inspect asset {0} and set its Asset Condition (Good or Damaged) before approving the return.").format(
			frappe.bold(doc.asset_name or doc.asset)
		)
		if not doc.is_new():
			# from the Employee profile page, which has no inspection fields: say where to record it
			message += "<br>" + _("Open {0} to record the inspection.").format(get_link_to_form(REQUEST, doc.name))
		frappe.throw(message, AssetConditionMissingError, title=_("Asset Condition Missing"))
	if doc.alt_condition == DAMAGED and not (doc.alt_damage_details or "").strip():
		frappe.throw(
			_("Describe the damage of asset {0} in Damage Details.").format(frappe.bold(doc.asset_name or doc.asset)),
			AssetConditionMissingError,
			title=_("Damage Details Missing"),
		)
	doc.alt_inspected_by = doc.alt_inspected_by or frappe.session.user
	doc.alt_inspection_date = doc.alt_inspection_date or nowdate()


def set_return_qty(doc):
	"""Quantity of a grouped asset: what the employee holds, or less. A single asset is always 1."""
	from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import held_qty, is_grouped_asset

	if not doc.asset or not is_grouped_asset(doc.asset):
		doc.alt_held_qty = doc.alt_return_qty = 1
		return
	held = held_qty(doc.asset).get(doc.employee, 0)
	doc.alt_held_qty = held
	doc.alt_return_qty = cint(doc.alt_return_qty) or held
	if not 0 < doc.alt_return_qty <= held:
		frappe.throw(
			_("{0} holds {1} of asset {2}. Enter a Quantity to Return from 1 to {1}.").format(
				frappe.bold(doc.employee_name or doc.employee), held, frappe.bold(doc.asset_name or doc.asset)
			),
			title=_("Quantity Not Available"),
		)


def set_deduction(doc):
	"""Damaged: the amount the handover recovers from salary, for HR to see and change before approving."""
	from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import asset_value

	if doc.alt_condition != DAMAGED or not cint(doc.alt_recover_from_salary):
		doc.alt_deduction_amount = 0
	elif flt(doc.alt_deduction_amount) < 0:
		frappe.throw(_("Enter a Deduction Amount above zero, or untick Recover From Salary."))
	elif not flt(doc.alt_deduction_amount):
		doc.alt_deduction_amount = asset_value(doc.asset, cint(doc.alt_return_qty) or 1)
		if not doc.alt_deduction_amount:
			doc.alt_recover_from_salary = 0  # nothing left to recover


def on_submit(doc, method=None):
	"""doc_events Asset Request on_submit, for an approved return:
	- inspected as Damaged: goes to Asset Repair at once (Pending, Responsible Employee); the asset
	  is Out of Order from now on and cannot be issued again;
	- the asset is taken back at once (ClickUp 14yr2e58tav): HR inspected it to approve, so it is in
	  HR's hands. A Receipt handover is made and submitted (Asset Movement, Custodian cleared, back to
	  the asset's location), so it leaves the employee's assets; it links the repair above."""
	if doc.request_type != "Return" or doc.status != "Approved":
		return
	if doc.alt_condition == DAMAGED:
		make_request_repair(doc)
	receive_on_approval(doc)


def receive_on_approval(request) -> str | None:
	if get_handover(request.name, submitted_only=True):
		return None
	draft = get_handover(request.name)
	handover = frappe.get_doc(HANDOVER, draft) if draft else build_handover(request)
	# approving the request is the permission check, as for the repair
	handover.flags.ignore_permissions = True
	if handover.is_new():
		handover.insert()
	handover.submit()
	frappe.msgprint(
		_("Asset {0} taken back from {1} with {2}.").format(
			frappe.bold(request.asset_name or request.asset),
			frappe.bold(request.employee_name or request.employee),
			get_link_to_form(HANDOVER, handover.name),
		),
		title=_("Asset Returned"),
		indicator="green",
	)
	return handover.name


def make_request_repair(request) -> str:
	existing = repair_of_request(request.name, request.asset)
	if existing:
		return existing
	repair = frappe.new_doc("Asset Repair")
	repair.update(
		{
			"asset": request.asset,
			"company": request.company,
			"failure_date": now_datetime(),
			"repair_status": "Pending",
			"description": _("Found damaged on the return requested by {0} ({1}) in {2}.").format(
				request.employee_name, request.employee, request.name
			)
			+ "\n\n"
			+ (request.alt_damage_details or "").strip(),
			"alt_responsible_employee": request.employee,
			"alt_asset_request": request.name,
		}
	)
	# HR may not have rights on Asset Repair; approving the request is the permission check
	repair.flags.ignore_permissions = True
	repair.insert()  # Draft / Pending: the Asset shows as Out of Order until repaired
	frappe.msgprint(
		_("Asset Repair {0} created for the damaged asset {1}.").format(
			get_link_to_form("Asset Repair", repair.name), frappe.bold(request.asset_name or request.asset)
		),
		title=_("Damage Reported"),
		indicator="orange",
	)
	return repair.name


def before_cancel(doc, method=None):
	"""doc_events Asset Request before_cancel: the asset was taken back with a handover on approval;
	that is undone first (it gives the asset back to the employee)."""
	handover = get_handover(doc.name, submitted_only=True)
	movement = None if handover else frappe.db.get_value(
		"Asset Movement", {"reference_doctype": REQUEST, "reference_name": doc.name, "docstatus": 1}, "name"
	)
	if movement and doc.request_type == "Issue":
		frappe.throw(
			_("Cancel {0} first: it gave the asset to {1}.").format(
				get_link_to_form("Asset Movement", movement), frappe.bold(doc.employee_name or doc.employee)
			),
			title=_("Asset Already Given"),
		)
	if handover and doc.request_type == "Issue":
		frappe.throw(
			_("Cancel {0} first: it gave the asset to {1}.").format(
				get_link_to_form(HANDOVER, handover), frappe.bold(doc.employee_name or doc.employee)
			),
			title=_("Asset Already Given"),
		)
	if handover:
		frappe.throw(
			_("Cancel {0} first: it took asset {1} back from {2}.").format(
				get_link_to_form(HANDOVER, handover), frappe.bold(doc.asset), frappe.bold(doc.employee_name or doc.employee)
			),
			title=_("Asset Already Returned"),
		)


def on_cancel(doc, method=None):
	"""doc_events Asset Request on_cancel: the draft repair opened by the approval goes with it
	(a submitted repair links to the request, so Frappe refuses the cancel first)."""
	for name in frappe.get_all("Asset Repair", filters={"alt_asset_request": doc.name, "docstatus": 0}, pluck="name"):
		frappe.delete_doc("Asset Repair", name, ignore_permissions=True)  # resets the Asset status


def repair_of_request(request: str, asset: str) -> str | None:
	return frappe.db.get_value(
		"Asset Repair", {"alt_asset_request": request, "asset": asset, "docstatus": ["!=", 2]}, "name"
	)


def request_repair(repair: str) -> bool:
	"""The repair was opened by a return request's approval (not by a handover)."""
	return bool(frappe.db.get_value("Asset Repair", repair, "alt_asset_request"))


def get_handover(request: str, submitted_only: bool = False) -> str | None:
	"""The handover made from `request`: the submitted one, else a draft."""
	docstatus = 1 if submitted_only else ["!=", 2]
	return frappe.db.get_value(
		HANDOVER, {"asset_request": request, "docstatus": docstatus}, "name", order_by="docstatus desc, creation desc"
	)


@frappe.whitelist()
def make_asset_movement(source_name: str, target_doc=None):
	"""Overrides HRMS's (hooks.py): a Return is received with an Employee Asset Handover (Receipt),
	the inspection carried over; an Issue keeps HRMS's Asset Movement."""
	request = frappe.get_doc(REQUEST, source_name)
	if request.request_type != "Return":
		return hrms_make_asset_movement(source_name, target_doc)

	request.check_permission("read")
	frappe.has_permission(HANDOVER, "create", throw=True)
	if request.docstatus != 1 or request.status != "Approved":
		frappe.throw(_("Approve the return request {0} first.").format(frappe.bold(request.name)))

	existing = get_handover(request.name)
	if existing:
		return frappe.get_doc(HANDOVER, existing)
	return build_handover(request)


def build_handover(request):
	"""The Receipt handover that takes back the asset of an approved return, inspection carried over."""
	location = frappe.db.get_value("Asset", request.asset, "location")
	handover = frappe.new_doc(HANDOVER)
	handover.update(
		{
			"transaction_type": "Receipt",
			"transaction_date": now_datetime(),
			"employee": request.employee,
			"company": request.company,
			"asset_request": request.name,
			"inspection_required": 1,
			"inspected_by": request.alt_inspected_by or frappe.session.user,
			"inspection_date": request.alt_inspection_date or nowdate(),
			"inspection_remarks": request.alt_inspection_remarks,
		}
	)
	for field in ("employee_name", "department"):
		if handover.meta.has_field(field):
			handover.set(field, frappe.db.get_value("Employee", request.employee, field))
	# a grouped asset (ClickUp 14yr2e58t39): the Quantity to Return of the request
	from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty

	held = available_qty(request.asset, "Receipt", request.employee) or 1
	qty = min(cint(request.alt_return_qty) or held, held)
	handover.append(
		"items",
		{
			"asset": request.asset,
			"asset_name": request.asset_name or frappe.db.get_value("Asset", request.asset, "asset_name"),
			"qty": qty,
			"available_qty": held,
			"current_location": location,
			"return_location": location,
			"condition": request.alt_condition or GOOD,
			"issue_description": request.alt_damage_details if request.alt_condition == DAMAGED else None,
		}
	)
	if request.alt_condition == DAMAGED:
		handover.items[0].recover_from_salary = cint(request.alt_recover_from_salary)
		handover.items[0].deduction_amount = flt(request.alt_deduction_amount)
	return handover


# --- Employee Asset Handover -------------------------------------------------------------
def validate_handover(handover):
	"""Called from the handover's validate: a receipt made from a return request matches it."""
	if not handover.asset_request:
		return
	request = frappe.db.get_value(
		REQUEST,
		handover.asset_request,
		["name", "docstatus", "status", "request_type", "employee", "asset", "alt_condition", "alt_damage_details"],
		as_dict=True,
	)
	link = get_link_to_form(REQUEST, handover.asset_request)
	if request and request.request_type == "Issue":
		# a grouped asset given on approval (setup/asset_request_issue.py)
		if request.docstatus != 1 or request.status != "Approved":
			frappe.throw(_("{0} is not an approved request.").format(link))
		if handover.transaction_type != "Issue" or handover.employee != request.employee:
			frappe.throw(_("{0} asks for an asset for {1}: make an Issue for that employee.").format(link, frappe.bold(request.employee)))
		return
	if not request or request.request_type != "Return" or request.docstatus != 1 or request.status != "Approved":
		frappe.throw(_("{0} is not an approved return request.").format(link))
	if handover.transaction_type != "Receipt" or handover.employee != request.employee:
		frappe.throw(
			_("{0} is a return by {1}: make a Receipt for that employee.").format(link, frappe.bold(request.employee))
		)

	other = frappe.db.get_value(
		HANDOVER,
		{"asset_request": request.name, "docstatus": ["!=", 2], "name": ["!=", handover.name or ""]},
		"name",
	)
	if other:
		frappe.throw(
			_("Return request {0} is already received with {1}.").format(link, get_link_to_form(HANDOVER, other)),
			ReturnAlreadyReceivedError,
			title=_("Already Received"),
		)

	row = next((r for r in handover.items if r.asset == request.asset), None)
	if not row:
		frappe.throw(_("Add asset {0} of return request {1} to the Assets table.").format(frappe.bold(request.asset), link))
	if request.alt_condition == DAMAGED and row.condition != DAMAGED:
		# else a damaged asset could come back as Good and be issued again
		frappe.throw(
			_("Row {0}: asset {1} was inspected as Damaged on {2}. Its Condition must stay Damaged.").format(
				row.idx, frappe.bold(request.asset), link
			),
			DamagedReceivedAsGoodError,
			title=_("Inspected as Damaged"),
		)
	if row.condition == DAMAGED and not (row.issue_description or "").strip():
		row.issue_description = request.alt_damage_details


# --- Employee profile page ----------------------------------------------------------------
def drop_received_returns(private: dict) -> dict:
	"""Approved requests whose handover is submitted are done (returns, grouped assets given), like HRMS's requests whose Asset
	Movement is submitted."""
	requests = (private or {}).get("asset_requests")
	if not requests:
		return private
	approved = [r.get("name") for r in requests if r.get("status") == "Approved"]
	if not approved:
		return private
	received = set(
		frappe.get_all(HANDOVER, filters={"asset_request": ["in", approved], "docstatus": 1}, pluck="asset_request")
	)
	private["asset_requests"] = [r for r in requests if r.get("name") not in received]
	return private


@frappe.whitelist(methods=["POST"])
def review_request(doctype: str, name: str, status: str, reason: str | None = None) -> dict:
	"""Overrides HRMS's (hooks.py): the same, with the profile's lists kept as get_profile gives them."""
	from alantech_erp.setup.employee_profile_documents import finish_private

	private = hrms_review_request(doctype=doctype, name=name, status=status, reason=reason)
	return finish_private(private, frappe.db.get_value(doctype, name, "employee"))
