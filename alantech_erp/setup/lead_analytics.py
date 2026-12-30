# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead: the section "Lead Analytics" with Campaign, then Medium.

ERPNext keeps it hidden while "Enable UTM" is off in Selling Settings, for every sales document. Only the Lead's
is opened here, that setting is not touched. Content, the third field, is hidden.

The address section below "State/Province | Country" holds the saved addresses and contacts only: on a new Lead it
was an empty box, so it is shown from the first save on.

Set once: later changes in Customize Form are kept.
"""

import json

import frappe

from alantech_erp.setup.zoho_layout import set_property

DOCTYPE = "Lead"
SECTION = "utm_analytics_section"
ORDER = (SECTION, "utm_campaign", "column_break_gkxo", "utm_medium", "utm_content")
SAVED_ADDRESSES = "alt_address_row_3"
FLAG = "alt_lead_analytics"


def execute():
	"""after_migrate"""
	if frappe.db.get_default(FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	meta = frappe.get_meta(DOCTYPE)
	fields = [df.fieldname for df in meta.fields]
	if not {SECTION, "utm_campaign", "utm_medium"} <= set(fields):
		return
	block = [f for f in ORDER if f in fields]
	at = fields.index(SECTION)
	order = [f for f in fields[:at] if f not in block] + block + [f for f in fields[at:] if f not in block]
	set_property(DOCTYPE, None, "field_order", json.dumps(order), "Data")
	set_property(DOCTYPE, SECTION, "hidden", "0", "Check")
	set_property(DOCTYPE, SECTION, "label", "Lead Analytics", "Data")
	set_property(DOCTYPE, SECTION, "collapsible", "0", "Check")
	if "utm_content" in fields:
		set_property(DOCTYPE, "utm_content", "hidden", "1", "Check")
	if SAVED_ADDRESSES in fields:
		set_property(DOCTYPE, SAVED_ADDRESSES, "depends_on", "eval:!doc.__islocal", "Data")
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)
