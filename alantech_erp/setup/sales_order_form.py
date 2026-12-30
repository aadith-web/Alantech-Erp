# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""after_migrate: the client's LPO (number, date, attachment) in the first section of the Sales Order, after
Delivery Date, as the order cannot be submitted without it (sales/sales_order.py before_submit).

Only while they are on another tab: a place given to them later on the Details tab (Customize Form) is kept.

The three are mandatory in the form of a draft, so saving asks for them. Not by "Mandatory" itself: an order
submitted without an LPO before must stay editable (Update), and one made in the background is a draft, asked
for its LPO when it is submitted. Set once: Customize Form can take it off again.
"""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPE = "Sales Order"
LPO_FIELDS = ("po_no", "po_date", "alt_lpo_attachment")
AFTER = "delivery_date"
MANDATORY = "eval:doc.docstatus == 0"
MANDATORY_FLAG = "alt_sales_order_lpo_mandatory"


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	frappe.clear_cache(doctype=DOCTYPE)
	meta = frappe.get_meta(DOCTYPE)
	order = [df.fieldname for df in meta.fields]
	if AFTER not in order or not all(f in order for f in LPO_FIELDS):
		return
	first_tab = _first_tab(meta)
	if not all(f in first_tab for f in LPO_FIELDS):
		order = [f for f in order if f not in LPO_FIELDS]
		at = order.index(AFTER) + 1
		order[at:at] = LPO_FIELDS
		make_property_setter(
			DOCTYPE, None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
		)
	# the date was shown only after the number was typed
	if meta.get_field("po_date").depends_on:
		make_property_setter(DOCTYPE, "po_date", "depends_on", "", "Code", validate_fields_for_doctype=False)
	if not frappe.db.get_default(MANDATORY_FLAG):
		for field in LPO_FIELDS:
			make_property_setter(
				DOCTYPE, field, "mandatory_depends_on", MANDATORY, "Code", validate_fields_for_doctype=False
			)
		frappe.db.set_default(MANDATORY_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _first_tab(meta):
	"""Fields before the first Tab Break (a Tab Break as the very first field opens the first tab)."""
	out = []
	for i, df in enumerate(meta.fields):
		if df.fieldtype == "Tab Break" and i:
			break
		out.append(df.fieldname)
	return out
