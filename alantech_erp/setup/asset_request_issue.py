# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approving an employee's request for an asset hands the asset over, so it is in their asset list at once.

HRMS only marks the request Approved: somebody had to open it again and make and submit an Asset Movement,
and until then the employee's list stayed empty. The request names an Asset Category, not which asset, so:

- Asset Request gets Asset to Give (HR only, free assets of the category and company).
- On approval: the asset picked there is given; the only free one is taken by itself; with several free,
  approving is refused until HR picks one; with none free the request is approved and waits.
- An approved request that still waits (also the ones approved before this) has a Give Asset button, and
  Hand over on the employee profile does the same (public/js/asset_request_give.js).

A single asset goes with an Asset Movement made from the request, as HRMS does. A grouped asset (Asset
Quantity above 1) goes with an Employee Asset Handover, quantity 1, because its holdings are counted there.
Returns: setup/asset_request_return.py.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, get_link_to_form, now_datetime

from alantech_erp.setup.asset_notify import notify_given, notify_request
from alantech_erp.setup.asset_request_return import HANDOVER, REQUEST, can_inspect, get_handover

MOVEMENT = "Asset Movement"
FIELD = "alt_issue_asset"

CUSTOM_FIELDS = {
	REQUEST: [
		{
			"fieldname": FIELD,
			"label": "Asset to Give",
			"fieldtype": "Link",
			"options": "Asset",
			"insert_after": "required_by",
			"depends_on": "eval:doc.request_type=='Issue'",
			"description": "Handed over to the employee when the request is approved.",
			"no_copy": 1,
		}
	]
}


class AssetNotChosenError(frappe.ValidationError):
	pass


def execute():
	"""after_migrate (hooks.py). Create-only, as for the return's fields."""
	create_custom_fields(CUSTOM_FIELDS, update=False)
	# requests carried out before the field was there: the list says Asset Pending without it
	for name, asset in frappe.db.sql(
		f"""select r.name, i.asset from `tabAsset Request` r
		join `tabAsset Movement` m on m.reference_doctype = 'Asset Request' and m.reference_name = r.name and m.docstatus = 1
		join `tabAsset Movement Item` i on i.parent = m.name
		where r.docstatus = 1 and r.request_type = 'Issue' and ifnull(r.{FIELD}, '') = ''"""
	):
		frappe.db.set_value(REQUEST, name, FIELD, asset, update_modified=False)


def free_assets(company, category, txt=""):
	from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import pickable_assets

	assets = pickable_assets({"transaction_type": "Issue", "company": company}, txt)
	return [a for a in assets if a.asset_category == category]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def asset_query(doctype, txt, searchfield, start, page_len, filters):
	frappe.has_permission(REQUEST, "submit", throw=True)
	filters = frappe._dict(filters or {})
	rows = [
		[a.name, a.asset_name, _("Available: {0}").format(a.qty), a.location]
		for a in free_assets(filters.company, filters.asset_category, txt or "")
	]
	return rows[cint(start) : cint(start) + (cint(page_len) or 20)]


def check_free(request, asset):
	if asset not in [a.name for a in free_assets(request.company, request.asset_category)]:
		frappe.throw(
			_("Asset {0} is not a free {1} of {2}. Pick another one in Asset to Give.").format(
				frappe.bold(asset), frappe.bold(request.asset_category), frappe.bold(request.company)
			),
			title=_("Asset Not Available"),
		)


# --- Asset Request (doc_events) -------------------------------------------------------------
def validate(doc, method=None):
	if doc.request_type != "Issue":
		doc.set(FIELD, None)
		return
	if not can_inspect(doc):
		# an employee asks for a category; which asset is HR's choice
		before = doc.get_doc_before_save()
		doc.set(FIELD, before.get(FIELD) if before else None)
		return
	if doc.status != "Approved":
		return
	if doc.get(FIELD):
		check_free(doc, doc.get(FIELD))
		return
	free = free_assets(doc.company, doc.asset_category)
	if len(free) == 1:
		doc.set(FIELD, free[0].name)
	elif free:
		message = _("{0} assets of {1} are free. Choose which one to give in Asset to Give, then approve.").format(
			len(free), frappe.bold(doc.asset_category)
		)
		if not doc.is_new():
			# from the Employee profile page, which has no such field
			message += "<br>" + _("Open {0} to choose it.").format(get_link_to_form(REQUEST, doc.name))
		frappe.throw(message, AssetNotChosenError, title=_("Choose the Asset"))


def on_submit(doc, method=None):
	notify_request(doc)
	if doc.request_type != "Issue" or doc.status != "Approved":
		return
	if doc.get(FIELD):
		hand_over(doc, doc.get(FIELD))
		return
	frappe.msgprint(
		_("No asset of {0} is free now, so nothing is given to {1} yet. When one is, open {2} and click Give Asset.").format(
			frappe.bold(doc.asset_category), frappe.bold(doc.employee_name or doc.employee), get_link_to_form(REQUEST, doc.name)
		),
		title=_("Approved, Asset Pending"),
		indicator="orange",
	)


def handed_over_with(request: str) -> tuple[str, str] | None:
	"""(doctype, name) of the document that carries the request out, a draft one too."""
	movement = frappe.db.get_value(
		MOVEMENT, {"reference_doctype": REQUEST, "reference_name": request, "docstatus": ["!=", 2]}, "name"
	)
	if movement:
		return MOVEMENT, movement
	handover = get_handover(request)
	return (HANDOVER, handover) if handover else None


def hand_over(request, asset: str):
	from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import is_grouped_asset

	details = frappe.db.get_value("Asset", asset, ["asset_name", "location"], as_dict=True)
	if is_grouped_asset(asset):
		doc = frappe.new_doc(HANDOVER)
		doc.update(
			{
				"transaction_type": "Issue",
				"transaction_date": now_datetime(),
				"employee": request.employee,
				"company": request.company,
				"asset_request": request.name,
			}
		)
		for field in ("employee_name", "department"):
			if doc.meta.has_field(field):
				doc.set(field, frappe.db.get_value("Employee", request.employee, field))
		doc.append("items", {"asset": asset, "qty": 1})
	else:
		doc = frappe.new_doc(MOVEMENT)
		doc.update(
			{
				"company": request.company,
				"purpose": "Issue",
				"transaction_date": now_datetime(),
				"reference_doctype": REQUEST,
				"reference_name": request.name,
			}
		)
		doc.append(
			"assets",
			{
				"asset": asset,
				"asset_name": details.asset_name,
				"company": request.company,
				"source_location": details.location,
				"to_employee": request.employee,
			},
		)
	# HR may not have rights on Asset Movement; approving the request is the permission check
	doc.flags.ignore_permissions = True
	doc.insert()
	doc.submit()
	frappe.msgprint(
		_("Asset {0} ({1}) given to {2} with {3}.").format(
			frappe.bold(details.asset_name or asset), asset,
			frappe.bold(request.employee_name or request.employee), get_link_to_form(doc.doctype, doc.name),
		),
		title=_("Asset Given"),
		indicator="green",
	)
	return doc


@frappe.whitelist()
def get_state(name: str) -> dict:
	"""For the form: what the approved request was carried out with, and whether the user can give the asset."""
	doc = frappe.get_doc(REQUEST, name)
	doc.check_permission("read")
	done = handed_over_with(name)
	can_give = doc.request_type == "Issue" and not done and can_inspect(doc)
	free = free_assets(doc.company, doc.asset_category) if can_give else []
	return {
		"done": done,
		"can_give": can_give,
		"name": doc.name,
		"request_type": doc.request_type,
		"employee": doc.employee,
		"employee_name": doc.employee_name or doc.employee,
		"company": doc.company,
		"asset_category": doc.asset_category,
		"free": free[0].name if len(free) == 1 else None,
		"free_count": len(free),
	}


@frappe.whitelist(methods=["POST"])
def give_asset(name: str, asset: str) -> None:
	"""Give Asset on an approved request nothing was handed over for."""
	doc = frappe.get_doc(REQUEST, name, for_update=True)
	doc.check_permission("submit")
	if doc.request_type != "Issue" or doc.docstatus != 1 or doc.status != "Approved":
		frappe.throw(_("{0} is not an approved request for an asset.").format(get_link_to_form(REQUEST, name)))
	done = handed_over_with(name)
	if done:
		frappe.throw(_("{0} is already carried out with {1}.").format(frappe.bold(name), get_link_to_form(*done)))
	check_free(doc, asset)
	doc.db_set(FIELD, asset)
	hand_over(doc, asset)
	notify_given(doc, asset)
