"""Employee profile > Assets shows every asset the employee holds, and the return notification says
it is a return (ClickUp 14yr2e58t39).

- HRMS lists only assets whose Custodian is the employee. A grouped asset (Asset Quantity above 1,
  e.g. 5 Laptops in one Asset record) has no Custodian: the quantities each employee holds are
  tracked by the submitted Employee Asset Handovers (ClickUp 14yr2e58hbm). So 3 laptops handed
  over (1 single + 2 of a grouped asset) showed as 1. add_grouped_assets adds the grouped holdings,
  with the quantity in the name ("Laptop (Qty 2)") and "Since" = the last handover that issued it.
  Wired into every profile call that answers with the private data (employee_profile_documents.py).
- The employee can return a grouped asset from the profile too: AlantechAssetRequest accepts a
  return of an asset the employee holds through handovers (HRMS checks the Custodian only), and an
  open return of a grouped asset blocks only that employee's next one. The handover made from the
  approved request receives the whole held quantity (setup/asset_request_return.py).
- HR's notification for a return request: "<employee> raised an asset return request" instead of
  HRMS's "raised an asset request" (Notification Log before_insert, hooks.py).

HRMS itself is not changed.
"""

import frappe
from frappe import _
from frappe.utils import escape_html, get_link_to_form, nowdate

from hrms.hr.doctype.asset_request.asset_request import AssetRequest

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import (
	CLOSED_ASSET_STATUSES,
	check_can_receive_asset,
	held_qty,
	is_grouped_asset,
)


# --- Employee profile > Assets -------------------------------------------------------------
def grouped_holdings(employee: str) -> list[dict]:
	"""The grouped assets `employee` holds, in the shape of HRMS's get_assets rows, plus qty."""
	grouped = frappe.get_all(
		"Asset",
		filters={"docstatus": 1, "asset_quantity": [">", 1], "status": ["not in", CLOSED_ASSET_STATUSES]},
		fields=["name", "asset_name", "item_name", "asset_category"],
	)
	if not grouped:
		return []
	held = held_qty([g.name for g in grouped], employee)
	assets = []
	for asset in grouped:
		qty = held.get((asset.name, employee), 0)
		if qty <= 0:
			continue
		asset.qty = qty
		asset.asset_name = _("{0} (Qty {1})").format(asset.asset_name or asset.item_name or asset.name, qty)
		asset.since = last_issued(asset.name, employee)
		assets.append(asset)
	return assets


def last_issued(asset: str, employee: str):
	rows = frappe.db.sql(
		"""
		select max(h.transaction_date)
		from `tabEmployee Asset Handover` h
		join `tabEmployee Asset Handover Item` i on i.parent = h.name and i.parenttype = 'Employee Asset Handover'
		where h.docstatus = 1 and h.transaction_type = 'Issue' and h.employee = %s and i.asset = %s
		""",
		(employee, asset),
	)
	return rows[0][0] if rows else None


def add_grouped_assets(private: dict, employee: str) -> dict:
	"""Adds the grouped holdings to HRMS's private["assets"], newest first like HRMS sorts them."""
	if not private or "assets" not in private or not employee:
		return private
	have = {a.get("name") for a in private["assets"] or []}
	extra = [a for a in grouped_holdings(employee) if a.name not in have]
	if extra:
		assets = list(private["assets"] or []) + extra
		private["assets"] = sorted(assets, key=lambda a: str(a.get("since") or ""), reverse=True)
	return private


# --- Asset Request: returning a grouped asset ----------------------------------------------
class AlantechAssetRequest(AssetRequest):
	"""override_doctype_class (hooks.py): a grouped asset can be returned by whoever holds it, and an
	Issue is refused for a Left / relieved employee (ClickUp 14yr2e595dm)."""

	def validate(self):
		super().validate()
		self.check_own_request()
		if self.request_type == "Issue" and self.employee:
			check_can_receive_asset(self.employee, nowdate(), self.employee_name)

	def check_own_request(self):
		"""HRMS refuses this on the employee profile only; the form let HR approve their own request."""
		if self.status not in ("Approved", "Rejected") or self.docstatus == 2:
			return
		if frappe.db.get_value("Employee", self.employee, "user_id") == frappe.session.user:
			frappe.throw(
				_("You cannot approve or reject your own request. Another HR user or the Managing Director has to do it."),
				frappe.PermissionError,
				title=_("Your Own Request"),
			)

	def validate_return(self):
		if not (self.asset and is_grouped_asset(self.asset)):
			return super().validate_return()
		if held_qty(self.asset).get(self.employee, 0) <= 0:
			frappe.throw(
				_("{0} does not hold asset {1}").format(
					frappe.bold(self.employee_name or self.employee), frappe.bold(self.asset)
				),
				title=_("Not the Custodian"),
			)
		# several employees can hold units of one grouped asset: one open return each
		open_return = frappe.db.exists(
			self.doctype,
			{
				"asset": self.asset,
				"employee": self.employee,
				"request_type": "Return",
				"docstatus": 0,
				"name": ["!=", self.name or ""],
			},
		)
		if open_return:
			frappe.throw(
				_("Asset {0} already has an open return request {1}").format(
					frappe.bold(self.asset), get_link_to_form(self.doctype, open_return)
				),
				title=_("Open Request Exists"),
			)


# --- HR notification -------------------------------------------------------------------------
def notification_before_insert(doc, method=None):
	"""Notification Log before_insert: HRMS's "raised an asset request" becomes "raised an asset
	return request" for a Return."""
	if doc.document_type != "Asset Request" or not doc.document_name:
		return
	request = frappe.db.get_value(
		"Asset Request", doc.document_name, ["request_type", "employee_name"], as_dict=True
	)
	if not request or request.request_type != "Return":
		return
	old, new = return_wording(request.employee_name)
	# Frappe's own before_insert (runs first) has copied the subject to the Title, which is what
	# the bell and the Notification Log list show; Subject is the email's
	for field in ("subject", "title"):
		if doc.get(field) == old:
			doc.set(field, new)


def return_wording(employee_name) -> tuple[str, str]:
	name = escape_html(employee_name)
	return _("{0} raised an asset request").format(name), _("{0} raised an asset return request").format(name)
