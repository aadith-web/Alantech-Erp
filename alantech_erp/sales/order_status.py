# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Order Status on the Sales Order: Zoho CRM's list, following ERPNext's own documents.

  Created     a draft
  Approved    submitted, with the client's LPO (sales/sales_order.py)
  Delivered   every item is delivered
  Cancelled   cancelled
"""

import frappe
from frappe.utils import flt

FIELD = "alt_order_status"
CREATED, APPROVED, DELIVERED, CANCELLED = STATUSES = ("Created", "Approved", "Delivered", "Cancelled")


def status_for(doc) -> str:
	if doc.docstatus == 0:
		return CREATED
	if doc.docstatus == 2:
		return CANCELLED
	return DELIVERED if flt(doc.per_delivered, 2) >= 100 else APPROVED


def on_change(doc, method=None):
	"""Sales Order on_change"""
	if not doc.meta.has_field(FIELD):
		return
	status = status_for(doc)
	if doc.get(FIELD) != status:
		doc.db_set(FIELD, status, update_modified=False)


def delivery_changed(doc, method=None):
	"""Delivery Note, and Sales Invoice with Update Stock, on_submit / on_cancel: ERPNext has updated % Delivered."""
	names = {row.get("against_sales_order") or row.get("sales_order") for row in doc.items} - {None, ""}
	for name in names:
		if frappe.db.exists("Sales Order", name):
			on_change(frappe.get_doc("Sales Order", name))
