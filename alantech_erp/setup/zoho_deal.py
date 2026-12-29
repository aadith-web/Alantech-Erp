# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The Deal (Opportunity) form as Zoho CRM's Deal: its fields, names and order.

Zoho                                here
  Deal Owner, Deal Name               opportunity_owner, title (the customer's name when left empty)
  Account Name, Contact Name          party_name, contact_person
  Amount, Closing Date                opportunity_amount, expected_closing
  Pipeline, Stage, Probability        alt_pipeline, sales_stage, probability
  Expected Revenue                    alt_expected_revenue = Amount x Probability
  Type, Lead Source, Campaign Source  opportunity_type, utm_source, utm_campaign
  Next Step                           alt_next_step
  Forecast Category, Currency, Rate   alt_forecast_category, currency, conversion_rate

Kept although Zoho has no such field, in the Internal Details tab: Status, Quotation, Sales Person, the won details,
company and date. Lost Reasons show on a lost Deal, Items when there are any. Zoho's Social Lead ID and Description are not
used (the Lead's Enquiry Description is kept hidden).
Hidden, not deleted: the rest. The layout is set once; later changes in Customize Form are kept.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

from alantech_erp.setup.zoho_layout import field, set_layout, set_property

DOCTYPE = "Opportunity"
EXPECTED = "alt_expected_revenue"

CUSTOM_FIELDS = {
	DOCTYPE: [
		field("alt_deal_section", "Deal Information", "Section Break", "naming_series"),
		field("alt_next_step", "Next Step", "Data", "contact_person"),
		field(EXPECTED, "Expected Revenue", "Currency", "probability", options="currency", read_only=1, no_copy=1),
		field("alt_description_section", "Description Information", "Section Break", "conversion_rate"),
		field("alt_internal_tab", "Internal Details", "Tab Break", "order_lost_reason"),
		field("alt_internal_section", "", "Section Break", "alt_internal_tab"),
	]
}
LAYOUT = (
	"alt_deal_section", "naming_series", "opportunity_owner", "title", "opportunity_from", "party_name", "opportunity_amount",
	"expected_closing", "alt_pipeline", "sales_stage", "probability", EXPECTED, "opportunity_type", "utm_source",
	"utm_campaign", "contact_person", "alt_next_step", "alt_forecast_category", "currency", "conversion_rate",
	"alt_description_section", "enquiry_description",
	"lost_detail_section", "lost_reasons", "order_lost_reason", "competitors",
	"contact_info",
	"primary_contact_section", "contact_email", "contact_mobile",
	"address_contact_section", "address_html", "column_break3", "contact_html",
	"alt_internal_tab",
	"alt_internal_section", "status", "alt_quotation", "alt_sales_person", "company", "transaction_date",
	"base_opportunity_amount", "alt_won_date", "alt_won_amount", "alt_won_by", "amended_from",
)
LAST = (
	"items_section", "items", "section_break_32", "base_total", "column_break_33", "total",
	"activities_tab", "open_activities_html", "all_activities_section", "all_activities_html",
	"notes_tab", "notes_html", "notes", "dashboard_tab",
)
LABELS = {
	"opportunity_owner": "Deal Owner",
	"title": "Deal Name",
	"transaction_date": "Deal Date",
	"base_opportunity_amount": "Amount (Company Currency)",
	"lost_detail_section": "Lost Reasons",
}
DEPENDS = {
	"opportunity_from": "eval:doc.opportunity_from && doc.opportunity_from!='Customer'",  # a Deal is made for a Customer
	"alt_quotation": "eval:doc.alt_quotation",
	"alt_sales_person": "eval:doc.alt_sales_person",
}


def execute():
	"""after_migrate, after setup/zoho_crm_fields.py"""
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	first = not frappe.db.exists("Custom Field", f"{DOCTYPE}-{EXPECTED}")
	create_custom_fields(CUSTOM_FIELDS, update=False)
	if not first:
		return
	frappe.clear_cache(doctype=DOCTYPE)
	set_layout(DOCTYPE, LAYOUT, LABELS, DEPENDS, (), LAST)
	set_property(DOCTYPE, "title", "hidden", "0", "Check")
	set_property(DOCTYPE, "opportunity_from", "default", "Customer", "Text")
	set_property(DOCTYPE, "opportunity_owner", "default", "__user", "Text")
	frappe.clear_cache(doctype=DOCTYPE)
	frappe.db.sql(
		f"update `tabOpportunity` set {EXPECTED} = ifnull(opportunity_amount, 0) * ifnull(probability, 0) / 100"
	)


# --- Opportunity (doc_events) ---
def expected(doc):
	return flt(flt(doc.get("opportunity_amount")) * flt(doc.get("probability")) / 100, 2)


def set_expected(doc, method=None):
	"""onload and validate"""
	if doc.meta.has_field(EXPECTED):
		doc.set(EXPECTED, expected(doc))


def on_change(doc, method=None):
	"""Also when the stage follows the quotation without a save (db_set)."""
	if doc.meta.has_field(EXPECTED) and flt(doc.get(EXPECTED), 2) != expected(doc):
		doc.set(EXPECTED, expected(doc))
		frappe.db.set_value(DOCTYPE, doc.name, EXPECTED, doc.get(EXPECTED), update_modified=False)
