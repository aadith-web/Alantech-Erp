# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead, Customer and Deal: ERPNext's fields that Zoho CRM's Leads, Accounts and Deals do not have are hidden,
not deleted. Kept: what our own flow uses (stage, tax, territory, GST, sales team, credit limit, qualification...).

Lead Source moves out of ERPNext's Analytics section, which is hidden on sites with UTM tracking off: Zoho has it
among the first fields. (The Deal's place for it is in fixtures/property_setter.json, its field_order.)

Runs once per doctype; later changes in Customize Form are kept.
"""

import json

import frappe

from alantech_erp.setup.zoho_layout import hide, set_property

HIDDEN = {
	"Lead": (
		"gender", "type", "request_type", "customer", "phone_ext", "market_segment", "fax",
		"company", "language", "disabled", "unsubscribed", "blog_subscriber", "other_info_tab",
	),
	"Customer": (
		"alias", "gender", "default_bank_account", "loyalty_points_tab", "internal_customer_section", "section_break_nrvh",
		"items_tab", "party_specific_items_section", "company_restrictions_section", "so_required",
		"dn_required", "sales_team_section", "customer_pos_id", "market_segment", "language",
	),
	"Opportunity": (
		"organization_details_section", "language", "first_response_time", "job_title", "whatsapp", "phone", "phone_ext",
		"alt_deal_stage",
	),
}
# shown only when there is something in it
DEPENDS = {
	"Opportunity": {"items_section": "eval:(doc.items || []).length"},
}
LABELS = {
	"Lead": {"job_title": "Title", "company_name": "Company", "annual_revenue": "Annual Revenue"},
	"Customer": {"customer_details": "Description"},
	"Opportunity": {
		"opportunity_type": "Type", "opportunity_amount": "Amount", "expected_closing": "Closing Date",
		"utm_campaign": "Campaign Source", "contact_person": "Contact Name",
	},
}
FLAG = "alt_zoho_crm_fields"


def execute():
	"""after_migrate"""
	done = json.loads(frappe.db.get_default(FLAG) or "[]")
	todo = [d for d in HIDDEN if d not in done and frappe.db.exists("DocType", d)]
	for doctype in todo:
		meta = frappe.get_meta(doctype)
		for fieldname in HIDDEN[doctype]:
			df = meta.get_field(fieldname)
			if df:
				hide(doctype, df)
		for fieldname, condition in DEPENDS.get(doctype, {}).items():
			if meta.get_field(fieldname):
				set_property(doctype, fieldname, "depends_on", condition, "Data")
		for fieldname, label in LABELS.get(doctype, {}).items():
			if meta.get_field(fieldname):
				set_property(doctype, fieldname, "label", label, "Data")
		if doctype == "Lead":
			_lead_source(meta)
		frappe.clear_cache(doctype=doctype)
	if todo:
		frappe.db.set_default(FLAG, json.dumps([*done, *todo]))


def _lead_source(meta):
	order = [df.fieldname for df in meta.fields]
	if not {"utm_source", "status"} <= set(order):
		return
	order.remove("utm_source")
	order.insert(order.index("status") + 1, "utm_source")
	set_property("Lead", None, "field_order", json.dumps(order), "Data")
