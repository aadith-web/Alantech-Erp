# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead form: the order of its sections and fields (the form fills rows of three, in this order).

  First Name, Last Name, Full Name / Enquiry/Description / Title, Lead Owner, Status / Qualification Status
  Contact Info       Email, Website, Mobile No / WhatsApp, Phone
  Organization       Company, Industry, Territory / No of Employees, Annual Revenue
  Marketing          Campaign, Medium, Lead Source (was Lead Analytics)
  Address & Contacts Address Line 1, City / State/Province, Country (two per row)
  saved addresses and contacts once the Lead is saved, Qualification (Qualified By, Qualified On)

Full Name shows while the Lead is being created too (public/js/lead.js fills it). The qualification fields are read
only and show once the Lead's customer has a quotation (onload): they are filled when the client accepts the quotation (sales/quotation.py qualify_lead).
Rows are closer together in public/css/alantech_desk.css (#page-Lead).

Set once: later changes in Customize Form are kept.
"""

import json

import frappe

from alantech_erp.setup.zoho_layout import set_property

DOCTYPE = "Lead"
FLAG = "alt_lead_form_layout_2"
ADDRESS_FLAG = "alt_lead_address_until_it_exists"
NO_ADDRESS = "eval:!(doc.__onload && doc.__onload.addr_list && doc.__onload.addr_list.length)"
ADDRESS_BLOCK = (
	"address_section", "address_line1", "column_break_38", "city", "state", "country",
	"address_html", "column_break2", "contact_html",
	"alt_address_row_2", "alt_address_col_2", "alt_address_row_3",
)
OPEN_FLAG = "alt_lead_default_status_open"
QUOTATION_FLAG = "alt_lead_qualification_after_quotation"
HAS_QUOTATION = "eval:doc.__onload && doc.__onload.alt_has_quotation"
# section -> its fields; the first has no section of its own
LAYOUT = (
	(
		"lead_owner", "status", "qualification_status", "alt_qualified_by", "alt_qualified_on", "alt_status_changed_on",
		"customer", "type", "request_type",
	),
	(
		"organization_section", "company_name", "industry", "market_segment", "column_break_28", "territory", "fax",
		"column_break_31", "no_of_employees", "annual_revenue",
	),
	("utm_analytics_section", "utm_campaign", "column_break_gkxo", "utm_medium", "utm_content", "utm_source"),
	(
		"address_section", "address_line1", "column_break_38", "city", "state", "country",
		"alt_address_row_2", "alt_address_col_2",
	),
)
READ_ONLY = ("qualification_status", "qualified_by", "qualified_on", "alt_qualified_by", "alt_qualified_on")


def execute():
	"""after_migrate"""
	_layout()
	_qualification_after_quotation()
	_new_lead_is_open()
	_address_until_it_exists()


def _address_until_it_exists():
	"""Once: the address typed on a Lead becomes an Address when it is saved (sales/lead.py address_on_update). From then
	on its card shows it, under the same title, and the four fields are hidden; they still follow the Address. They
	are back when the Lead has no Address. (The sections of patches/v16/lead_address_pairs.py are left empty; a new
	site never had them.)"""
	if frappe.db.get_default(ADDRESS_FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	order = [df.fieldname for df in frappe.get_meta(DOCTYPE).fields]
	block = [f for f in ADDRESS_BLOCK if f in order]
	if "address_section" not in block:
		return
	at = order.index("address_section")
	order = [f for f in order[:at] if f not in block] + block + [f for f in order[at:] if f not in block]
	set_property(DOCTYPE, None, "field_order", json.dumps(order), "Data")
	for fieldname in ("address_line1", "city", "state", "country"):
		if fieldname in block:
			set_property(DOCTYPE, fieldname, "depends_on", NO_ADDRESS, "Code")
	for fieldname in ("address_html", "contact_html"):
		if fieldname in block:
			set_property(DOCTYPE, fieldname, "depends_on", "eval:!doc.__islocal", "Code")
	frappe.db.set_default(ADDRESS_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _new_lead_is_open():
	"""Once: the status of a new Lead. "Lead" cannot be picked any more (sales/lead.py NOT_SELECTABLE)."""
	if frappe.db.get_default(OPEN_FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	set_property(DOCTYPE, "status", "default", "Open", "Text")
	frappe.db.set_default(OPEN_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _qualification_after_quotation():
	if frappe.db.get_default(QUOTATION_FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	meta = frappe.get_meta(DOCTYPE)
	for fieldname in (*READ_ONLY, "qualification_tab"):
		if meta.get_field(fieldname):
			set_property(DOCTYPE, fieldname, "depends_on", HAS_QUOTATION, "Code")
	frappe.db.set_default(QUOTATION_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def onload(doc, method=None):
	"""Lead: whether its customer has a quotation (a cancelled one does not count); the qualification fields wait for it."""
	doc.set_onload("alt_has_quotation", has_quotation(doc.name))


def has_quotation(lead):
	customers = frappe.get_all("Customer", filters={"lead_name": lead}, pluck="name")
	quotation = {"docstatus": ["<", 2]}
	return bool(
		(customers and frappe.db.exists("Quotation", {**quotation, "quotation_to": "Customer", "party_name": ["in", customers]}))
		or frappe.db.exists("Quotation", {**quotation, "quotation_to": "Lead", "party_name": lead})
	)


def _layout():
	if frappe.db.get_default(FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	meta = frappe.get_meta(DOCTYPE)
	fields = [df.fieldname for df in meta.fields]
	if not {"col_break123", "contact_info_tab", "organization_section", "address_section", "utm_analytics_section"} <= set(fields):
		return
	first, organization, marketing, address = ([f for f in block if f in fields] for block in LAYOUT)
	moved = {*first, *organization, *marketing, *address}
	order = []
	for fieldname in fields:
		if fieldname not in moved:
			order.append(fieldname)
		if fieldname == "col_break123":
			order += first
		elif fieldname == "organization_section":
			order += organization + marketing + address
	set_property(DOCTYPE, None, "field_order", json.dumps(order), "Data")
	set_property(DOCTYPE, "utm_analytics_section", "label", "Marketing", "Data")
	set_property(DOCTYPE, "lead_name", "depends_on", "eval:1", "Code")
	for fieldname in READ_ONLY:
		if fieldname in fields:
			set_property(DOCTYPE, fieldname, "read_only", "1", "Check")
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)
