# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approval Steps for every transaction: which documents can use them, their amount, and the band.

The workflow is built by setup/approval_workflow.py. A document whose active workflow is built from
steps gets its band (alt_approval_band) here on every save, is submitted only through the workflow, and
is logged in Approval Request (sales/approval_request.py). Quotation and Purchase Order do the same in
their own code, with picked approvers.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from alantech_erp.setup.approval_workflow import APPROVED, BAND_FIELD, BUILT_FIELD, OWN_FLOW, REJECTED

MODULES = {
	"Accounts", "Selling", "Buying", "Stock", "Manufacturing", "Subcontracting", "Assets", "Maintenance", "Projects",
}
MORE = {"Expense Claim", "Employee Advance", "Estimation", "Technical Offer", "Commission Payout"}
# Made and submitted by ERPNext itself, nobody approves them
INTERNAL = {
	"Asset Depreciation Schedule", "Asset Shift Allocation", "BOM Update Log", "Bank Transaction", "Item Standard Cost",
	"POS Closing Entry", "POS Invoice", "POS Invoice Merge Log", "POS Opening Entry", "Process Deferred Accounting",
	"Process Payment Reconciliation", "Process Period Closing Voucher", "Process Subscription",
	"Repost Accounting Ledger", "Repost Item Valuation", "Repost Payment Ledger", "Serial and Batch Bundle",
	"Stock Closing Entry", "Stock Reservation Entry", "Supplier Scorecard Period", "Unreconcile Payment",
}

# Amount in company currency; the larger one where a document has two sides
AMOUNTS = {
	"Payment Entry": ("base_paid_amount", "base_received_amount"),
	"Journal Entry": ("total_debit", "total_credit"),
	"Stock Entry": ("total_outgoing_value", "total_incoming_value"),
	"Employee Advance": ("advance_amount",),
	"Asset": ("net_purchase_amount", "purchase_amount"),
	"Timesheet": ("base_total_billable_amount", "base_total_costing_amount"),
	"BOM": ("base_total_cost",),
}
COMMON = ("base_grand_total", "grand_total", "total_amount", "total_payable", "amount", "total_cost", "total")
RATES = ("conversion_rate", "exchange_rate")


def step_doctypes():
	"""Documents that can have Approval Steps."""
	rows = frappe.get_all(
		"DocType", filters={"is_submittable": 1, "istable": 0, "issingle": 0}, fields=["name", "module", "custom"]
	)
	return sorted(
		r.name for r in rows if r.name not in INTERNAL and (r.module in MODULES or r.name in MORE or r.custom)
	)


def supports_steps(doctype):
	return doctype in step_doctypes()


def extend_bootinfo(bootinfo):
	"""For the Workflow form: where to show Approval Steps."""
	if "System Manager" in frappe.get_roles():
		bootinfo.alt_step_doctypes = step_doctypes()


# --------------------------------------------------------------------------- amount
def _amount_fields(meta):
	if meta.name in AMOUNTS:
		return [f for f in AMOUNTS[meta.name] if meta.has_field(f)]
	return next(([f] for f in COMMON if meta.has_field(f)), [])


def _item_table(meta):
	"""Material Request and others with no total of their own: the item rows have the amount."""
	field = meta.get_field("items")
	return "items" if field and frappe.get_meta(field.options).has_field("amount") else None


def has_amount(doctype):
	meta = frappe.get_meta(doctype)
	return bool(_amount_fields(meta) or _item_table(meta))


def amount_of(doc):
	"""The document's amount in company currency (0 when it has none)."""
	fields = _amount_fields(doc.meta)
	if not fields:
		return sum(flt(r.get("amount")) for r in doc.get("items") or []) if _item_table(doc.meta) else 0.0
	amount = max(abs(flt(doc.get(f))) for f in fields)
	if fields[0].startswith("base_") or doc.doctype in ("Journal Entry", "Stock Entry", "Asset"):
		return amount
	rate = next((flt(doc.get(f)) for f in RATES if doc.meta.has_field(f)), 0)
	return amount * (rate or 1)


# --------------------------------------------------------------------------- documents (hooks.py "*")
def _built():
	"""Documents whose active workflow is built from steps, without Quotation and Purchase Order."""
	cache = getattr(frappe.local, "alt_built_flows", None)
	if cache is None:
		cache = set()
		if frappe.db.table_exists("Workflow") and frappe.db.has_column("Workflow", BUILT_FIELD):
			cache = set(frappe.get_all("Workflow", filters={"is_active": 1, BUILT_FIELD: 1}, pluck="document_type"))
			cache -= set(OWN_FLOW)
		frappe.local.alt_built_flows = cache
	return cache


def validate(doc, method=None):
	"""Store the band; past the first approver the amount cannot move to another band."""
	if doc.doctype not in _built() or doc.docstatus != 0 and not _just_approved(doc):
		return
	_approval_status(doc)
	if doc.docstatus != 0:
		return
	from alantech_erp.setup.approval_workflow import band_of, flow_rows

	rows = flow_rows(doc.doctype)
	number = band_of(rows, amount_of(doc))
	before = doc.get_doc_before_save()
	old = before.get("workflow_state") if before else None
	if old in {r.workflow_state for r in rows} and old != rows[0].workflow_state:
		if number != cint(before.get(BAND_FIELD)):
			frappe.throw(
				_("An approver has already approved this amount. Reject it first to change the amount."), title=_("Amount Locked")
			)
	doc.set(BAND_FIELD, number)


def _just_approved(doc):
	before = doc.get_doc_before_save()
	return doc.docstatus == 1 and before and before.docstatus == 0


def _approval_status(doc):
	"""Expense Claim: HRMS submits it only with its own Approval Status set."""
	field = doc.meta.get_field("approval_status")
	state = doc.get("workflow_state")
	if not field or APPROVED not in (field.options or "").split("\n"):
		return
	doc.approval_status = state if state in (APPROVED, REJECTED) else "Draft"


def only_through_workflow(doc, method=None):
	"""before_submit / before_cancel"""
	if doc.doctype in _built():
		from alantech_erp.sales.workflow_guard import check

		check(doc)


def workflow_saved(workflow, method=None):
	"""Workflow on_update: the band field on the document, and nothing cached from before."""
	for key in ("alt_built_flows", "alt_flow_doctypes"):
		if hasattr(frappe.local, key):
			delattr(frappe.local, key)
	if not cint(workflow.get(BUILT_FIELD)) or workflow.document_type in OWN_FLOW:
		return
	if not frappe.get_meta(workflow.document_type).has_field(BAND_FIELD):
		from frappe.custom.doctype.custom_field.custom_field import create_custom_field

		create_custom_field(
			workflow.document_type,
			{
				"fieldname": BAND_FIELD,
				"label": "Approval Band",
				"fieldtype": "Int",
				"hidden": 1,
				"read_only": 1,
				"no_copy": 1,
				"print_hide": 1,
				"module": "AlanTech",
			},
		)
	_set_bands(workflow.document_type)


def _set_bands(doctype):
	"""Drafts and documents already waiting when the workflow is made: no band yet."""
	from alantech_erp.setup.approval_workflow import band_of, flow_rows

	rows = flow_rows(doctype)
	for name in frappe.get_all(doctype, filters={"docstatus": 0, BAND_FIELD: ["in", [0, None]]}, pluck="name"):
		doc = frappe.get_doc(doctype, name)
		frappe.db.set_value(doctype, name, BAND_FIELD, band_of(rows, amount_of(doc)), update_modified=False)
