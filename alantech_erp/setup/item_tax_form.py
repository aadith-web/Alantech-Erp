# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales and purchase forms where tax is chosen per item (sales/item_taxes.py):

  items        a Tax column (the Item Tax Template) after the discount
  total        directly below the items, as in Zoho CRM: sub total, discount, tax with its lines, grand total. Drawn as a
               summary panel (public/css/alantech_desk.css "Total below the items", public/js/item_taxes.js)
  Tax Details  the tax lines made from the items and what is seldom needed (shipping rule, freight lines, rounding).
               Opened with the link in the total panel (public/js/item_taxes.js). The template of the whole document is
               hidden: nobody picks it any more
  Item         one field "Tax" in Details; the table in the Tax tab stays for taxes by tax category or date

The layout is set once per form; later changes in Customize Form are kept."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from alantech_erp.sales.item_taxes import DOCTYPES
from alantech_erp.setup.zoho_layout import set_property

BREAKS = ("Section Break", "Tab Break")
# the section and the column break of ERPNext the panel is built with
PANEL = {
	"Quotation": ("totals", "alt_total_column"),
	"Sales Order": ("totals_section", "alt_total_column"),
	"Delivery Note": ("totals_section", "column_break3"),
	"Sales Invoice": ("totals_section", "column_break5"),
	"Supplier Quotation": ("totals", "column_break_37"),
	"Purchase Order": ("totals", "column_break_39"),
	"Purchase Receipt": ("totals", "column_break3"),
	"Purchase Invoice": ("totals", "column_break_40"),
}
LEFT = ("total_net_weight", "base_total", "base_discount_amount", "base_total_taxes_and_charges", "base_grand_total",
	"base_rounding_adjustment", "base_rounded_total", "base_in_words")
# beside the panel, where there is room: short texts and terms of the document
BESIDE = {
	"Quotation": ("alt_delivery_period", "alt_payment_terms", "alt_description"),
	"Sales Order": ("alt_description", "incoterm", "named_place"),
	"Delivery Note": ("incoterm", "named_place", "shipping_rule", "remarks", "instructions"),
	"Sales Invoice": ("incoterm", "named_place", "shipping_rule", "remarks"),
	"Supplier Quotation": ("incoterm", "named_place", "shipping_rule"),
	"Purchase Order": ("incoterm", "named_place", "shipping_rule"),
	"Purchase Receipt": ("incoterm", "named_place", "shipping_rule", "remarks", "instructions"),
	"Purchase Invoice": ("incoterm", "named_place", "shipping_rule", "remarks"),
}
RIGHT = ("total", "additional_discount_percentage", "discount_amount", "apply_discount_on", "total_taxes_and_charges", "grand_total",
	"rounding_adjustment", "rounded_total", "in_words", "total_advance", "advance_paid", "outstanding_amount")
TAX_SECTION = "taxes_section"
TAX_DETAILS = ("taxes_and_charges", "taxes", "tax_category", "shipping_rule", "incoterm", "named_place",
	"is_cash_or_non_trade_discount", "additional_discount_account", "coupon_code", "disable_rounded_total",
	"use_company_roundoff_cost_center")
LABELS = {
	"total": "Sub Total",
	"additional_discount_percentage": "Discount (%)",
	"discount_amount": "Discount",
	"total_taxes_and_charges": "Tax",
	"rounding_adjustment": "Adjustment",
	TAX_SECTION: "Tax Details",
}
# shown elsewhere: under the table, or as the lines of the tax
HIDDEN = ("taxes_and_charges", "total_qty", "net_total", "base_net_total", "taxes_and_charges_added", "taxes_and_charges_deducted",
	"base_taxes_and_charges_added", "base_taxes_and_charges_deducted")
ITEM_FIELD = {
	"fieldname": "alt_item_tax", "label": "Tax", "fieldtype": "Link", "options": "Item Tax Template", "insert_after": "item_group",
	"allow_in_quick_entry": 1, "in_list_view": 0,
	"description": "Filled in as Tax when this item is added to a quotation, order or invoice.",
}


def execute():
	"""after_migrate, after setup/zoho_quotation.py, setup/zoho_sales_order.py and setup/item_discount.py"""
	for doctype in DOCTYPES:
		once(f"alt_item_tax_form_{frappe.scrub(doctype)}", doctype, set_form)
		once(f"alt_item_tax_column_{frappe.scrub(doctype)}", f"{doctype} Item", set_item_table)
		once(f"alt_discount_on_{frappe.scrub(doctype)}", doctype, set_discount_on)
	set_item()


def once(flag, doctype, method):
	if frappe.db.get_default(flag) or not frappe.db.exists("DocType", doctype):
		return
	frappe.clear_cache(doctype=doctype)
	method(doctype)
	frappe.clear_cache(doctype=doctype)
	frappe.db.set_default(flag, "1")


def set_form(doctype):
	meta = frappe.get_meta(doctype)
	order = new_order([(df.fieldname, df.fieldtype) for df in meta.fields], *PANEL[doctype], BESIDE[doctype])
	if not order:
		return
	set_property(doctype, None, "field_order", json.dumps(order), "Data")
	for fieldname, label in LABELS.items():
		if meta.has_field(fieldname):
			set_property(doctype, fieldname, "label", label, "Data")
	for fieldname in HIDDEN:
		if meta.has_field(fieldname):
			set_property(doctype, fieldname, "hidden", "1", "Check")
	for fieldname, prop, value in (
		(PANEL[doctype][0], "label", "Total"), (PANEL[doctype][0], "collapsible", "0"), (PANEL[doctype][0], "hidden", "0"),
		(TAX_SECTION, "collapsible", "0"), (TAX_SECTION, "hidden", "0"), ("total_taxes_and_charges", "depends_on", ""),
	):
		set_property(doctype, fieldname, prop, value, "Data" if prop in ("label", "depends_on") else "Check")
	for fieldname, condition in (
		("base_total_taxes_and_charges", "eval:flt(doc.conversion_rate) && flt(doc.conversion_rate) != 1"),
		("advance_paid", "eval:doc.advance_paid"), ("total_advance", "eval:doc.total_advance"),
		("outstanding_amount", "eval:doc.docstatus == 1 || doc.total_advance"),
	):
		if meta.has_field(fieldname):
			set_property(doctype, fieldname, "depends_on", condition, "Data")


def set_discount_on(doctype):
	"""Net Total or Grand Total: in the panel under the discount (it was hidden, or closed in Tax Details)."""
	meta = frappe.get_meta(doctype)
	names = [df.fieldname for df in meta.fields]
	if not {"apply_discount_on", "discount_amount"} <= set(names):
		return
	names.remove("apply_discount_on")
	names.insert(names.index("discount_amount") + 1, "apply_discount_on")
	set_property(doctype, None, "field_order", json.dumps(names), "Data")
	for prop, value, prop_type in (
		("hidden", "0", "Check"), ("label", "Discount On", "Data"),
		("description", "Net Total: the discount is taken before tax. Grand Total: after tax.", "Text"),
	):
		set_property(doctype, "apply_discount_on", prop, value, prop_type)


def new_order(fields, section, column, beside=()):
	"""`fields`: (fieldname, fieldtype) in the form's order. The panel goes to the end of the section the item table is
	in, the tax details right after it; every other field keeps its place."""
	names = [name for name, _type in fields]
	types = dict(fields)
	if not {"items", section, column, TAX_SECTION} <= set(names):
		return None
	have = lambda wanted: [name for name in wanted if name in types]  # noqa: E731
	block = [section, *have(beside), *have(LEFT), column, *have(RIGHT), TAX_SECTION]
	block += [name for name in have(TAX_DETAILS) if name not in block]
	# fields other apps and the site added to these two sections stay in the tax details
	for start in (section, TAX_SECTION):
		at = names.index(start) + 1
		while at < len(names) and types[names[at]] not in BREAKS:
			if names[at] not in block and types[names[at]] != "Column Break":
				block.append(names[at])
			at += 1
	names = [name for name in names if name not in block]
	at = next((i for i in range(names.index("items") + 1, len(names)) if types[names[i]] in BREAKS), len(names))
	return names[:at] + block + names[at:]


def set_item_table(doctype):
	meta = frappe.get_meta(doctype)
	names = [df.fieldname for df in meta.fields]
	if "item_tax_template" not in names or "discount_percentage" not in names:
		return
	names.remove("item_tax_template")
	names.insert(names.index("discount_percentage") + 1, "item_tax_template")
	set_property(doctype, None, "field_order", json.dumps(names), "Data")
	for prop, value, prop_type in (
		("label", "Tax", "Data"), ("in_list_view", "1", "Check"), ("columns", "1", "Int"), ("hidden", "0", "Check"),
		("read_only", "0", "Check"),
	):
		set_property(doctype, "item_tax_template", prop, value, prop_type)


# --- Item ---
def set_item():
	new = not frappe.db.exists("Custom Field", f"Item-{ITEM_FIELD['fieldname']}")
	meta = frappe.get_meta("Item")
	field = {**ITEM_FIELD, "insert_after": "gst_hsn_code" if meta.has_field("gst_hsn_code") else "item_group"}
	create_custom_fields({"Item": [field]}, update=False)
	if not new:
		return
	frappe.clear_cache(doctype="Item")
	for row in frappe.get_all(
		"Item Tax", filters={"parenttype": "Item"}, fields=["parent", "item_tax_template", "tax_category", "minimum_net_rate",
		"maximum_net_rate", "valid_from"], order_by="parent, idx"
	):
		if is_general(row) and not frappe.db.get_value("Item", row.parent, "alt_item_tax"):
			frappe.db.set_value("Item", row.parent, "alt_item_tax", row.item_tax_template, update_modified=False)


def is_general(row):
	return bool(
		row.get("item_tax_template") and not row.get("tax_category") and not row.get("minimum_net_rate") and not row.get("maximum_net_rate")
	)


def item_validate(doc, method=None):
	"""Tax and the table's row without conditions are the same thing: the one that was changed counts."""
	if not doc.meta.has_field("alt_item_tax"):
		return
	row = next((row for row in doc.get("taxes") or [] if is_general(row)), None)
	in_table = row.item_tax_template if row else None
	if doc.get("alt_item_tax") == in_table:
		return
	before = doc.get_doc_before_save()
	typed = doc.get("alt_item_tax") if doc.is_new() or not before else doc.get("alt_item_tax") != before.get("alt_item_tax")
	if not typed:
		doc.alt_item_tax = in_table
	elif not doc.alt_item_tax:
		doc.set("taxes", [r for r in doc.taxes if r is not row])
	elif row:
		row.item_tax_template = doc.alt_item_tax
	else:
		doc.append("taxes", {"item_tax_template": doc.alt_item_tax})
