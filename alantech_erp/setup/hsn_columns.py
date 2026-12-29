# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""HSN/SAC (India Compliance) as a column: in the item tables of the sales documents and in the Item list.

Runs after every migrate, so it also works when India Compliance is installed later. A property already set on
the site (Customize Form) is kept.
"""

import frappe

from alantech_erp.setup.zoho_layout import set_property

FIELD = "gst_hsn_code"
DOCTYPES = ("Quotation Item", "Sales Order Item", "Delivery Note Item", "Sales Invoice Item", "Item")


def execute():
	for doctype in DOCTYPES:
		if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).get_field(FIELD):
			continue
		properties = [("label", "HSN Code", "Data"), ("in_list_view", "1", "Check"), ("columns", "1", "Int")]
		if doctype == "Item":
			properties = [("label", "HSN Code", "Data"), ("in_list_view", "1", "Check"), ("in_standard_filter", "1", "Check")]
		for prop, value, prop_type in properties:
			if not frappe.db.exists("Property Setter", {"doc_type": doctype, "field_name": FIELD, "property": prop}):
				set_property(doctype, FIELD, prop, value, prop_type)
		frappe.clear_cache(doctype=doctype)
