# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Fields of the lead inactivity rule (sales/lead_inactivity.py): CRM Settings > Lead Inactivity and the
Lead's hidden date of its last status change. The "Inactive" status is in fixtures/property_setter.json.

execute() runs after every migrate; the days are filled in once and kept after that.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from alantech_erp.sales.lead_inactivity import DAYS, ENABLED, SETTINGS, STATUS_CHANGED_ON, WARN

DEFAULTS = {DAYS: 30, WARN: 7}

CUSTOM_FIELDS = {
	SETTINGS: [
		{
			"fieldname": "alt_lead_inactivity_section",
			"fieldtype": "Section Break",
			"label": "Lead Inactivity",
			"insert_after": "auto_creation_of_contact",
		},
		{
			"fieldname": ENABLED,
			"fieldtype": "Check",
			"label": "Move Leads Without Activity to Inactive",
			"insert_after": "alt_lead_inactivity_section",
			"description": "Checked once a day. Finished leads (Converted, Deal, Quotation, Junk, Not Qualified...) and Contact in Future are not moved.",
		},
		{"fieldname": "alt_lead_inactivity_column", "fieldtype": "Column Break", "insert_after": ENABLED},
		{
			"fieldname": DAYS,
			"fieldtype": "Int",
			"label": "Inactive After (Days)",
			"insert_after": "alt_lead_inactivity_column",
			"non_negative": 1,
			"depends_on": f"eval:doc.{ENABLED}",
			"mandatory_depends_on": f"eval:doc.{ENABLED}",
			"description": "Days without any task or activity",
		},
		{
			"fieldname": WARN,
			"fieldtype": "Int",
			"label": "Warn Before (Days)",
			"insert_after": DAYS,
			"non_negative": 1,
			"depends_on": f"eval:doc.{ENABLED}",
			"description": "The lead is amber in the Lead list for this many days before it is moved",
		},
	],
	"Lead": [
		{
			"fieldname": STATUS_CHANGED_ON,
			"fieldtype": "Datetime",
			"label": "Status Changed On",
			"insert_after": "status",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"print_hide": 1,
		},
	],
}


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	for field, value in DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": SETTINGS, "field": field}):
			frappe.db.set_single_value(SETTINGS, field, value, update_modified=False)
	frappe.clear_document_cache(SETTINGS, SETTINGS)
