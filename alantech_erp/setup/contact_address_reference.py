# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Contact and Address: the Reference section (the Links table) is not shown.

The link itself is still filled and saved when the record is made from a Customer, Lead or Supplier.
Is Primary Contact was in that section and is still needed, so it moves up beside the contact's name.
Contact: User Id and Status are not shown either, and there is no More Information section: its fields come
after Company Name (move_more_information).

Contact: the Address field is not shown (hide_address): addresses are added on the Customer, Lead or Supplier.

Disabled (Address) and Unsubscribed (Contact, which has no Disabled) are shown once the record is saved.

Set once: a section shown again in Customize Form stays shown."""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

SECTIONS = {"Contact": "contact_details", "Address": "linked_with"}


def execute():
	for doctype, section in SECTIONS.items():
		if not frappe.get_meta(doctype).get_field(section):
			continue
		if frappe.db.exists("Property Setter", {"doc_type": doctype, "field_name": section, "property": "hidden"}):
			continue
		if doctype == "Contact":
			keep_primary_contact()
		make_property_setter(doctype, section, "hidden", "1", "Check", validate_fields_for_doctype=False)
	move_more_information()
	hide_address()
	hide_on_new()


def keep_primary_contact():
	order = [df.fieldname for df in frappe.get_meta("Contact").fields]
	if "is_primary_contact" not in order or "gender" not in order:
		return
	order.remove("is_primary_contact")
	order.insert(order.index("gender") + 1, "is_primary_contact")
	make_property_setter(
		"Contact", None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
	)


def move_more_information():
	"""The section's fields go after Company Name and the empty section is hidden, with User Id and Status."""
	section = "more_info"
	if frappe.db.exists("Property Setter", {"doc_type": "Contact", "field_name": section, "property": "hidden"}):
		return
	frappe.clear_cache(doctype="Contact")
	fields = frappe.get_meta("Contact").fields
	order = [df.fieldname for df in fields]
	if not {section, "company_name"} <= set(order):
		return
	inside = []
	for df in fields[order.index(section) + 1 :]:
		if df.fieldtype in ("Section Break", "Tab Break"):
			break
		if df.fieldtype != "Column Break" and df.fieldname != "company_name":
			inside.append(df.fieldname)
	order = [f for f in order if f not in inside]
	at = order.index("company_name") + 1
	order[at:at] = inside
	make_property_setter(
		"Contact", None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
	)
	for fieldname in (section, "user", "status"):
		make_property_setter("Contact", fieldname, "hidden", "1", "Check", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Contact")


def hide_address():
	if not frappe.get_meta("Contact").get_field("address"):
		return
	if frappe.db.exists("Property Setter", {"doc_type": "Contact", "field_name": "address", "property": "hidden"}):
		return
	make_property_setter("Contact", "address", "hidden", "1", "Check", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Contact")


def hide_on_new():
	for doctype in SECTIONS:
		for fieldname in ("disabled", "unsubscribed"):
			df = frappe.get_meta(doctype).get_field(fieldname)
			if not df or df.depends_on:
				continue
			if frappe.db.exists("Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": "depends_on"}):
				continue
			make_property_setter(
				doctype, fieldname, "depends_on", "eval:!doc.__islocal", "Code", validate_fields_for_doctype=False
			)
