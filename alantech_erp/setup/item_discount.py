# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Discount per item row on every ERPNext document that prices its items.

ERPNext has the fields (discount_percentage, discount_amount) and the calculation; they were inside
the closed "Discount and Margin" section of the row, and only for an item with a Price List Rate.
Here: Discount (%) is a column of the Items table, and both fields are always shown in the row. For a
rate typed by hand public/js/item_discount.js makes that rate the Price List Rate the discount is on.

Runs after every migrate. A property already changed on the site (Customize Form) is kept.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ITEM_TABLES = (
	"Quotation Item",
	"Sales Order Item",
	"Sales Invoice Item",
	"Delivery Note Item",
	"POS Invoice Item",
	"Supplier Quotation Item",
	"Purchase Order Item",
	"Purchase Receipt Item",
	"Purchase Invoice Item",
)

PROPERTIES = (
	("discount_percentage", "label", "Discount (%)", "Data"),
	("discount_percentage", "in_list_view", "1", "Check"),
	("discount_percentage", "columns", "1", "Int"),
	("discount_percentage", "depends_on", "", "Data"),
	("discount_amount", "label", "Discount Amount (per unit)", "Data"),
	("discount_amount", "depends_on", "", "Data"),
	("discount_and_margin", "collapsible", "0", "Check"),
)


def execute():
	for doctype in ITEM_TABLES:
		if not frappe.db.exists("DocType", doctype):
			continue
		meta = frappe.get_meta(doctype)
		for fieldname, prop, value, prop_type in PROPERTIES:
			if not meta.get_field(fieldname):
				continue
			if frappe.db.exists("Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": prop}):
				continue
			make_property_setter(doctype, fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
		frappe.clear_cache(doctype=doctype)
