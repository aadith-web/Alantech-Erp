# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Quote Stage on the Quotation: Zoho CRM's list, following our approval flow (sales/quotation.py).

  Draft                    being prepared or approved, not sent yet
  Open                     sent to the client
  Negotiation, Final offer submission, On Hold
                           picked by the salesperson while the client has the quotation
  Confirmed                the client accepted
  Order Won                its Sales Order is submitted
  Order Lost / Cancelled   the client rejected it (Lost As Cancelled), or it was cancelled
  Revised                  the client asked for a revision; the new version starts at Draft

The stage never moves the approval: any other value that is set goes back to the one the flow gives.
"""

import frappe

from alantech_erp.sales import CLIENT_APPROVED, LOST, LOST_AS_FIELD, REVISION_REQUESTED, SENT_TO_CLIENT, STAGE_CANCELLED

FIELD = "alt_quote_stage"
DRAFT, OPEN, NEGOTIATION, FINAL_OFFER, ON_HOLD, CONFIRMED, WON, ORDER_LOST, CANCELLED, REVISED = STAGES = (
	"Draft", "Open", "Negotiation", "Final offer submission", "On Hold", "Confirmed", "Order Won", "Order Lost",
	"Cancelled", "Revised",
)
WITH_CLIENT = (OPEN, NEGOTIATION, FINAL_OFFER, ON_HOLD)


def stage_for(doc) -> str:
	state = doc.get("workflow_state")
	if state == REVISION_REQUESTED:
		return REVISED
	if doc.docstatus == 2:
		return CANCELLED
	if state == LOST or doc.status == "Lost":
		return CANCELLED if doc.get(LOST_AS_FIELD) == STAGE_CANCELLED else ORDER_LOST
	if doc.docstatus == 0:
		return DRAFT
	if doc.status in ("Ordered", "Partially Ordered"):
		return WON
	if state == CLIENT_APPROVED:
		return CONFIRMED
	if state in (None, "", SENT_TO_CLIENT):
		return doc.get(FIELD) if doc.get(FIELD) in WITH_CLIENT else OPEN
	return OPEN


def on_change(doc, method=None):
	"""Quotation on_change: after every save, submit and cancel."""
	if not doc.meta.has_field(FIELD):
		return
	stage = stage_for(doc)
	if doc.get(FIELD) != stage:
		doc.db_set(FIELD, stage, update_modified=False)


def sales_order_changed(doc, method=None):
	"""Sales Order on_submit / on_cancel: ERPNext has updated the status of its quotations."""
	for name in {row.prevdoc_docname for row in doc.items if row.get("prevdoc_docname")}:
		if frappe.db.exists("Quotation", name):
			on_change(frappe.get_doc("Quotation", name))
