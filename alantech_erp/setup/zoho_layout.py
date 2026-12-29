# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Puts the fields of a form in the order of the same form in Zoho CRM and hides the rest (not deleted).
Used by setup/zoho_quotation.py, setup/zoho_sales_order.py and setup/zoho_crm_fields.py."""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def field(fieldname, label, fieldtype, insert_after, **more):
	return {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "insert_after": insert_after, **more}


def set_property(doctype, fieldname, prop, value, prop_type):
	make_property_setter(doctype, fieldname, prop, value, prop_type, for_doctype=not fieldname, validate_fields_for_doctype=False)


def hide(doctype, df):
	"""A required field without a default is not hidden: it would stop every later change in Customize Form
	(its section is hidden instead)."""
	if not df.hidden and not (df.reqd and not df.default):
		set_property(doctype, df.fieldname, "hidden", "1", "Check")


def set_layout(doctype, layout, labels, depends, hidden_in_layout, last=("connections_tab",)):
	"""`layout`: the fields shown, in order. `last`: the tabs after everything else, as they are."""
	meta = frappe.get_meta(doctype)
	fields = {df.fieldname: df for df in meta.fields}
	order = [f for f in layout if f in fields]
	placed = set(order)
	left = []
	for df in meta.fields:  # in the form's order, so an anchor comes before what follows it
		if df.fieldname in placed:
			continue
		if getattr(df, "is_custom_field", False) and not df.hidden and not df.fieldname.startswith("alt_") and df.fieldname not in last:
			# another app's or the site's own field: after the field it belongs to, else after the last one shown
			at = order.index(df.insert_after) + 1 if df.insert_after in placed else len(order)
			order.insert(at, df.fieldname)
			placed.add(df.fieldname)
		elif df.fieldname not in last:
			left.append(df)
	# what is left goes behind a hidden tab
	tabs = [df.fieldname for df in left if df.fieldtype == "Tab Break"]
	order += tabs + [df.fieldname for df in left if df.fieldname not in tabs]
	order += [f for f in last if f in fields]
	for df in left:
		if df.fieldtype != "Column Break":
			hide(doctype, df)
	set_property(doctype, None, "field_order", json.dumps(order), "Data")
	for fieldname, label in labels.items():
		if fieldname in fields:
			set_property(doctype, fieldname, "label", label, "Data")
	for fieldname, condition in depends.items():
		if fieldname in fields:
			set_property(doctype, fieldname, "depends_on", condition, "Data")
	for df in fields.values():
		if df.fieldname in hidden_in_layout:
			hide(doctype, df)
		elif df.fieldname in layout and df.fieldname in SHOWN_BY_LAYOUT and df.hidden:
			set_property(doctype, df.fieldname, "hidden", "0", "Check")


# ERPNext hides these on some sites; Zoho's form has them
SHOWN_BY_LAYOUT = ("in_words", "rounded_total", "additional_discount_percentage", "discount_amount")


def set_item_table(doctype, hidden, properties):
	meta = frappe.get_meta(doctype)
	for fieldname in hidden:
		df = meta.get_field(fieldname)
		if df:
			hide(doctype, df)
	for fieldname, prop, value, prop_type in properties:
		if meta.get_field(fieldname):
			set_property(doctype, fieldname, prop, value, prop_type)
