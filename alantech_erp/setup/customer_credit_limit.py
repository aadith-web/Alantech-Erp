# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer: Credit Limit, Overdue Limit and Bypass as plain fields while the site has one company.

ERPNext keeps them in the table Credit & Overdue Limits, one row per company, and its credit check reads that table.
It stays the only place that counts: public/js/customer.js shows its row in these fields and writes what is typed
back into it (with the company), and here the fields are filled from the row on every save, for lists and reports.
With a second company the table is shown again instead of the fields.

The Payment Terms Template (was in another tab) comes first in the same section.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils import cint, flt

# field on the Customer -> field of the row (public/js/customer.js ALT_CREDIT_FIELDS)
FIELDS = {
	"alt_credit_limit": "credit_limit",
	"alt_overdue_limit": "overdue_billing_threshold",
	"alt_bypass_credit_check": "bypass_credit_limit_check",
}

FLAG = "alt_customer_credit_fields"
BLOCK = (
	"alt_credit_section", "payment_terms", "alt_credit_column_1", "alt_credit_limit", "alt_credit_column_2",
	"alt_overdue_limit", "alt_bypass_credit_check",
)


def execute():
	"""after_migrate"""
	if not frappe.db.exists("DocType", "Customer Credit Limit"):
		return
	common = {"no_copy": 1, "print_hide": 1}
	fields = [
		{"fieldname": "alt_credit_section", "label": "Payment Terms and Credit Limit", "fieldtype": "Section Break", "insert_after": "accounts"},
		{"fieldname": "alt_credit_limit", "label": "Credit Limit", "fieldtype": "Currency", "insert_after": "alt_credit_column_1", **common},
		{"fieldname": "alt_credit_column_1", "fieldtype": "Column Break", "insert_after": "alt_credit_section"},
		{"fieldname": "alt_overdue_limit", "label": "Overdue Limit", "fieldtype": "Currency", "insert_after": "alt_credit_column_2", **common},
		{"fieldname": "alt_credit_column_2", "fieldtype": "Column Break", "insert_after": "alt_credit_limit"},
		{
			"fieldname": "alt_bypass_credit_check",
			"label": "Bypass credit limit check at sales order",
			"fieldtype": "Check",
			"insert_after": "alt_overdue_limit",
			**common,
		},
	]
	missing = [f for f in fields if not frappe.db.exists("Custom Field", {"dt": "Customer", "fieldname": f["fieldname"]})]
	if missing:
		create_custom_fields({"Customer": missing})
	_order()


def _order():
	"""Once: the fields together in the Accounting tab, the Payment Terms Template first."""
	if frappe.db.get_default(FLAG):
		return
	frappe.clear_cache(doctype="Customer")
	order = [df.fieldname for df in frappe.get_meta("Customer").fields]
	if "accounts" not in order:
		return
	block = [f for f in BLOCK if f in order]
	order = [f for f in order if f not in block]
	at = order.index("accounts") + 1
	order[at:at] = block
	make_property_setter(
		"Customer", None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
	)
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def fill_from_row(doc, method=None):
	"""Customer validate"""
	if not doc.meta.has_field("alt_credit_limit"):
		return
	companies = frappe.get_all("Company", pluck="name", limit=2)
	rows = [row for row in doc.get("credit_limits") or [] if row.company == companies[0]] if len(companies) == 1 else []
	row = rows[0] if rows else {}
	for field, source in FIELDS.items():
		value = row.get(source)
		doc.set(field, cint(value) if field == "alt_bypass_credit_check" else flt(value))
