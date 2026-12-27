"""RFQ mandatory before Purchase Order (Flow & Requirements 2.1, step 3).

A stock item can be on a Purchase Order only when its row comes from a submitted Supplier Quotation
that was made against a submitted Request for Quotation:

	PO row > Supplier Quotation Item > Request for Quotation

Not covered: non-stock items and items ticked "Exempt from RFQ Rule". Switched on per Company.
"""

import frappe
from frappe import _


def validate(doc, method=None):
	if not frappe.get_cached_value("Company", doc.company, "alt_require_rfq_before_po"):
		return
	if _is_being_rejected(doc):
		return  # an approver must be able to reject a PO that has no RFQ

	errors = [
		_(
			"Row {0}: RFQ is required for item {1} before a Purchase Order can be created. "
			"Create an RFQ, submit the supplier quotation, then create the Purchase Order from it."
		).format(row.idx, frappe.bold(row.item_code))
		for row in doc.items
		if _needs_rfq(row.item_code) and not _has_rfq(doc, row)
	]
	if errors:
		frappe.throw("<br>".join(errors), title=_("RFQ Required"))


def _is_being_rejected(doc):
	before = doc.get_doc_before_save()
	return bool(before) and doc.get("workflow_state") == "Rejected" and before.get("workflow_state") != "Rejected"


def _needs_rfq(item_code):
	item = frappe.get_cached_value("Item", item_code, ["is_stock_item", "alt_rfq_exempt"], as_dict=True)
	return bool(item and item.is_stock_item and not item.alt_rfq_exempt)


def _has_rfq(doc, row):
	if not row.supplier_quotation_item:
		return False

	quoted = frappe.db.get_value(
		"Supplier Quotation Item",
		row.supplier_quotation_item,
		["parent", "item_code", "request_for_quotation"],
		as_dict=True,
	)
	if not quoted or not quoted.request_for_quotation or quoted.item_code != row.item_code:
		return False

	quotation = frappe.db.get_value("Supplier Quotation", quoted.parent, ["docstatus", "supplier"], as_dict=True)
	if not quotation or quotation.docstatus != 1 or quotation.supplier != doc.supplier:
		return False

	return frappe.db.get_value("Request for Quotation", quoted.request_for_quotation, "docstatus") == 1