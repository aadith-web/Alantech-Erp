"""Minimum quantity requests (Flow & Requirements 2.1, step 2 "Auto Material Request").

Hourly: for each reorder row of an item (type Purchase), when the stock on hand is at or below the
minimum and no Material Request is open for that item and warehouse, a draft Material Request is
made for the reorder quantity.

Uses ERPNext's reorder rows and its Stock Settings switch ("Raise Material Request when stock
reaches re-order level", which must be on to keep the rows). ERPNext's own daily job is stopped,
because it compares projected quantity, not stock on hand.
"""

from math import ceil

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate
from frappe.utils.nestedset import get_descendants_of

from erpnext.stock.reorder_item import get_items_for_reorder

NOTIFY_ROLE = "Purchase Manager"
STANDARD_JOB = "erpnext.stock.reorder_item.reorder_item"
THIS_JOB = "alantech_erp.purchase.min_qty.create_requests"


def create_requests():
	"""Scheduled job. Returns the names of the Material Requests created."""
	if not cint(frappe.db.get_single_value("Stock Settings", "auto_indent")):
		frappe.log("Minimum quantity check skipped: auto re-order is off in Stock Settings")
		return []

	created = []
	checked = failed = 0
	for item_code, rows in get_items_for_reorder().items():
		for row in rows:
			if not _is_checked(row):
				continue
			checked += 1
			# one bad item must not stop the others
			frappe.db.savepoint("min_qty")
			try:
				if _stock_on_hand(item_code, row) <= flt(row.warehouse_reorder_level) and not _has_open_request(
					item_code, row.warehouse
				):
					created.append(_create_request(item_code, row))
			except Exception:
				frappe.db.rollback(save_point="min_qty")
				failed += 1
				frappe.log_error(title=f"Minimum quantity request failed: {item_code}")
	# shown in the Scheduled Job Log of this job
	frappe.log(
		f"Minimum quantity check: {checked} rows checked, {len(created)} requests created"
		f" ({', '.join(created) or 'none'}), {failed} failed"
	)
	return created


def _is_checked(row):
	return bool(
		row.material_request_type == "Purchase"
		and not row.has_variants
		and flt(row.warehouse_reorder_level) > 0
		and flt(row.warehouse_reorder_qty) > 0
	)


def _stock_on_hand(item_code, row):
	warehouses = [row.warehouse]
	if row.warehouse_group:  # "Check in (group)" on the reorder row
		warehouses = [row.warehouse_group, *get_descendants_of("Warehouse", row.warehouse_group)]
	quantities = frappe.get_all(
		"Bin", filters={"item_code": item_code, "warehouse": ("in", warehouses)}, pluck="actual_qty"
	)
	return sum(flt(qty) for qty in quantities)


def _has_open_request(item_code, warehouse):
	"""Open: draft or submitted, not stopped, not rejected and not yet fully received."""
	names = frappe.get_all(
		"Material Request Item",
		filters={"item_code": item_code, "warehouse": warehouse, "docstatus": ("<", 2)},
		pluck="parent",
	)
	if not names:
		return False

	filters = [
		["name", "in", names],
		["docstatus", "<", 2],
		["status", "not in", ["Stopped", "Cancelled", "Received", "Issued", "Transferred"]],
		["per_received", "<", 100],
	]
	if frappe.db.has_column("Material Request", "workflow_state"):
		filters.append(["workflow_state", "!=", "Rejected"])
	return bool(frappe.get_all("Material Request", filters=filters, limit=1))


def _create_request(item_code, row):
	item = frappe.get_cached_value("Item", item_code, ["stock_uom", "purchase_uom", "lead_time_days"], as_dict=True)
	uom = item.purchase_uom or item.stock_uom
	factor = 1.0
	if uom != item.stock_uom:
		factor = flt(
			frappe.db.get_value("UOM Conversion Detail", {"parent": item_code, "uom": uom}, "conversion_factor")
		) or 1.0
	qty = flt(row.warehouse_reorder_qty) / factor
	if frappe.db.get_value("UOM", uom, "must_be_whole_number"):
		qty = ceil(qty)
	required_by = add_days(nowdate(), cint(item.lead_time_days))

	request = frappe.new_doc("Material Request")
	request.update(
		{
			"company": frappe.get_cached_value("Warehouse", row.warehouse, "company"),
			"material_request_type": "Purchase",
			"transaction_date": nowdate(),
			"schedule_date": required_by,
			"auto_created_via_reorder": 1,
		}
	)
	request.append(
		"items",
		{
			"item_code": item_code,
			"warehouse": row.warehouse,
			"qty": qty,
			"uom": uom,
			"stock_uom": item.stock_uom,
			"conversion_factor": factor,
			"schedule_date": required_by,
		},
	)
	request.insert(ignore_permissions=True)  # left as a draft for the purchase user to review
	return request.name


def setup_notifications():
	"""after_migrate: stop ERPNext's reorder job and add the in-app and email Notifications."""
	frappe.db.set_value("Scheduled Job Type", {"method": STANDARD_JOB}, "stopped", 1)
	frappe.db.set_value("Scheduled Job Type", {"method": THIS_JOB}, "create_log", 1)
	for channel in ("System Notification", "Email"):
		name = f"Minimum Quantity Request ({channel})"
		if frappe.db.exists("Notification", name):
			continue  # keeps recipients changed on the site
		frappe.get_doc(
			{
				"doctype": "Notification",
				"name": name,
				"subject": _("Material Request {0} raised: stock at minimum").format("{{ doc.name }}"),
				"document_type": "Material Request",
				"event": "New",
				"channel": channel,
				"condition_type": "Python",
				"condition": "doc.auto_created_via_reorder == 1",
				"message": "{% for d in doc.items %}<p>{{ d.item_code }}: {{ d.qty }} {{ d.uom }} for {{ d.warehouse }}</p>{% endfor %}<p><a href='{{ frappe.utils.get_url_to_form(doc.doctype, doc.name) }}'>Open {{ doc.name }}</a></p>",
				"recipients": [{"receiver_by_role": NOTIFY_ROLE}],
				"enabled": 1,
			}
		).insert(ignore_permissions=True)