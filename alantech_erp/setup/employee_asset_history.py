# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee profile > Assets: what HRMS's section leaves out.

HRMS lists the assets held now and the requests still under way (open, approved and not handed over yet,
rejected in the last days). A cancelled request disappears and a returned asset leaves no trace.
get_asset_history gives public/js/employee_profile_assets.js the rest, one section "Asset History":

  requests  the cancelled, withdrawn and older rejected requests. Not one whose asset was handed over: the
            asset itself is listed, under Assigned Assets or, given back, in the history
  returned  every asset the employee gave back: from which date to which, the condition, the request
            (Asset Movement for single assets, Employee Asset Handover for grouped ones)
  held      the assets held now, with their open return request

create_return_request lets HR raise the return from the employee's profile; employees use HRMS's own.
Read for whoever may read the Employee record, like the rest of the private profile.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_datetime, get_fullname
from hrms.hr.page.employee_profile.employee_profile import get_asset_requests, get_assets, get_user_employee

from alantech_erp.setup.asset_request_return import HANDOVER, REQUEST, drop_received_returns
from alantech_erp.setup.employee_profile_assets import add_grouped_assets

LIMIT = 50
MOVEMENT = "Asset Movement"


@frappe.whitelist()
def get_asset_history(employee: str) -> dict:
	frappe.has_permission("Employee", "read", doc=employee, throw=True)
	held = add_grouped_assets({"assets": get_assets(employee)}, employee)["assets"]
	open_returns = {
		r.asset: r.name
		for r in frappe.get_all(
			REQUEST,
			filters={"employee": employee, "request_type": "Return", "docstatus": 0, "status": "Open"},
			fields=["name", "asset"],
		)
	}
	is_self = employee == get_user_employee()
	return {
		"is_self": is_self,
		"can_return": is_self or _is_hr(),
		"held": [{"asset": a.get("name"), "open_return": open_returns.get(a.get("name"))} for a in held],
		"requests": _past_requests(employee),
		"returned": _returned(employee),
	}


@frappe.whitelist(methods=["POST"])
def create_return_request(employee: str, asset: str, reason: str | None = None) -> str:
	"""HR raises the return for the employee. AlantechAssetRequest checks that the employee holds the asset."""
	frappe.has_permission("Employee", "read", doc=employee, throw=True)
	if not _is_hr():
		frappe.throw(_("Only HR can raise a return request for another employee"), frappe.PermissionError)
	request = frappe.get_doc(
		{
			"doctype": REQUEST,
			"request_type": "Return",
			"employee": employee,
			"company": frappe.db.get_value("Employee", employee, "company"),
			"asset": asset,
			"reason": cstr(reason).strip() or None,
		}
	)
	return request.insert().name


def _is_hr() -> bool:
	return bool(frappe.has_permission(REQUEST, "submit") and frappe.has_permission(REQUEST, "create"))


# --- requests that are over -------------------------------------------------------------------
def _past_requests(employee: str) -> list[dict]:
	shown = drop_received_returns({"asset_requests": get_asset_requests(employee)})["asset_requests"]
	requests = frappe.get_all(
		REQUEST,
		filters={"employee": employee, "name": ["not in", [r.name for r in shown] or [""]]},
		# an approved one is handed over or received: its asset is listed
		or_filters={"docstatus": 2, "status": ["in", ["Cancelled", "Rejected"]]},
		fields=[
			"name", "request_type", "status", "docstatus", "asset_category", "asset", "asset_name",
			"rejection_reason", "creation", "modified", "modified_by",
		],
		order_by="creation desc",
		limit=LIMIT,
	)
	user = frappe.db.get_value("Employee", employee, "user_id")
	for r in requests:
		if cint(r.docstatus) == 2 or r.status == "Cancelled":
			# HR's cancel of an approved request leaves its Status as it was
			r.state = "Withdrawn" if user and r.modified_by == user else "Cancelled"
		else:
			r.state = "Rejected"
		r.by = get_fullname(r.pop("modified_by"))
	return requests


# --- assets given back ---------------------------------------------------------------------------
def _returned(employee: str) -> list[dict]:
	rows = frappe.db.sql(
		"""
		select i.asset, m.transaction_date as returned_on, 1 as qty, m.name as document, m.purpose,
			i.to_employee, m.reference_doctype, m.reference_name
		from `tabAsset Movement` m
		join `tabAsset Movement Item` i on i.parent = m.name and i.parenttype = 'Asset Movement'
		where m.docstatus = 1 and i.from_employee = %(employee)s
			and ifnull(i.to_employee, '') != %(employee)s
		order by m.transaction_date desc
		limit %(limit)s
		""",
		{"employee": employee, "limit": LIMIT},
		as_dict=True,
	)
	for row in rows:
		row.document_type = MOVEMENT
	by_handover = {(r.reference_name, r.asset): r for r in rows if r.reference_doctype == HANDOVER}
	for item in _handover_items(employee, "Receipt"):
		row = by_handover.get((item.handover, item.asset))
		if not row:  # a grouped asset has no Asset Movement
			row = frappe._dict(asset=item.asset, returned_on=item.date)
			rows.append(row)
		row.update(
			document_type=HANDOVER,
			document=item.handover,
			qty=cint(item.qty) or 1,
			condition=item.condition,
			request=item.asset_request,
		)
	for row in rows:
		if row.pop("reference_doctype", None) == REQUEST:
			row.request = row.reference_name
		row.pop("reference_name", None)

	rows.sort(key=lambda r: get_datetime(r.returned_on), reverse=True)
	rows = rows[:LIMIT]
	names = {r.asset for r in rows}
	if not names:
		return []
	asset_names = dict(
		frappe.get_all("Asset", filters={"name": ["in", list(names)]}, fields=["name", "asset_name"], as_list=True)
	)
	issued = _issue_dates(employee, names)
	for row in rows:
		row.asset_name = asset_names.get(row.asset) or row.asset
		before = [d for d in issued.get(row.asset, []) if d <= get_datetime(row.returned_on)]
		row.issued_on = max(before) if before else None
		if row.get("to_employee"):
			row.to_employee_name = frappe.db.get_value("Employee", row.to_employee, "employee_name")
	return rows


def _handover_items(employee: str, transaction_type: str) -> list[dict]:
	return frappe.db.sql(
		"""
		select h.name as handover, h.transaction_date as date, h.asset_request, i.asset, i.qty, i.`condition`
		from `tabEmployee Asset Handover` h
		join `tabEmployee Asset Handover Item` i on i.parent = h.name and i.parenttype = 'Employee Asset Handover'
		where h.docstatus = 1 and h.employee = %s and h.transaction_type = %s
		""",
		(employee, transaction_type),
		as_dict=True,
	)


def _issue_dates(employee: str, assets: set[str]) -> dict:
	dates = {}
	for asset, date in frappe.db.sql(
		"""
		select i.asset, m.transaction_date
		from `tabAsset Movement` m
		join `tabAsset Movement Item` i on i.parent = m.name and i.parenttype = 'Asset Movement'
		where m.docstatus = 1 and i.to_employee = %(employee)s and i.asset in %(assets)s
		""",
		{"employee": employee, "assets": list(assets)},
	):
		dates.setdefault(asset, []).append(get_datetime(date))
	for item in _handover_items(employee, "Issue"):
		if item.asset in assets:
			dates.setdefault(item.asset, []).append(get_datetime(item.date))
	return dates
