# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead: the Qualification section is read only. It is filled when the client accepts the customer's quotation
(sales/quotation.py qualify_lead). It is not shown while the Lead is being created. Set once: a later change in Customize Form is kept."""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

FIELDS = ("qualification_status", "qualified_by", "qualified_on")


def execute():
	meta = frappe.get_meta("Lead")
	hide_on_new(meta)
	for fieldname in FIELDS:
		if not meta.get_field(fieldname):
			continue
		if frappe.db.exists("Property Setter", {"doc_type": "Lead", "field_name": fieldname, "property": "read_only"}):
			continue
		make_property_setter("Lead", fieldname, "read_only", "1", "Check", validate_fields_for_doctype=False)


def hide_on_new(meta):
	"""The section is shown from the first save on."""
	section = None
	for df in meta.fields:
		if df.fieldtype in ("Section Break", "Tab Break"):
			section = df
		if df.fieldname == FIELDS[0]:
			break
	if not section or section.fieldtype != "Section Break":
		return
	if frappe.db.exists("Property Setter", {"doc_type": "Lead", "field_name": section.fieldname, "property": "depends_on"}):
		return
	make_property_setter(
		"Lead", section.fieldname, "depends_on", "eval:!doc.__islocal", "Code", validate_fields_for_doctype=False
	)
