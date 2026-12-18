"""Lead: IDs by two-digit year (CRM-LEAD-26-00024) and the list search by mobile number.

    execute()  after_migrate: Lead.naming_series options, Mobile No / WhatsApp in_standard_filter,
               Lead.mobile_search (hidden digits-only copy of both numbers, filled on save) and
               its backfill for existing leads.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPE = "Lead"
# ERPNext: "CRM-LEAD-.YYYY.-" (CRM-LEAD-2026-00024). New leads get the two-digit year.
NAMING_SERIES_OPTIONS = "CRM-LEAD-.YY.-"
SEARCH_FIELDS = ("mobile_no", "whatsapp_no")
MOBILE_SEARCH_FIELD = {
	"fieldname": "mobile_search",
	"label": "Mobile Search",
	"fieldtype": "Data",
	"insert_after": "whatsapp_no",
	"hidden": 1,
	"read_only": 1,
	"no_copy": 1,
	"print_hide": 1,
	"report_hide": 1,
}


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return  # ERPNext not installed on this site

	make_property_setter(
		DOCTYPE, "naming_series", "options", NAMING_SERIES_OPTIONS, "Text", validate_fields_for_doctype=False
	)
	for fieldname in SEARCH_FIELDS:
		make_property_setter(DOCTYPE, fieldname, "in_standard_filter", 1, "Check", validate_fields_for_doctype=False)
	create_custom_fields({DOCTYPE: [MOBILE_SEARCH_FIELD]}, update=True)
	backfill_mobile_search()
	frappe.clear_cache(doctype=DOCTYPE)


def backfill_mobile_search():
	"""Leads saved before mobile_search existed: fill it from their numbers (update_modified off)."""
	from alantech_erp.sales.lead import mobile_search_text

	for lead in frappe.get_all("Lead", fields=["name", "mobile_no", "whatsapp_no", "mobile_search"]):
		value = mobile_search_text(lead.mobile_no, lead.whatsapp_no)
		if (lead.mobile_search or "") != value:
			frappe.db.set_value("Lead", lead.name, "mobile_search", value, update_modified=False)
