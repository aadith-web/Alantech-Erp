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

Kept although Zoho has no such field: Deal Date, Status (read only) and Quotation in Deal Information; Sales Person, the
won details and company in the hidden tab Internal Details (_no_internal_tab). Lost Reasons show on a lost Deal, Items when there are any. Zoho's Social Lead ID and Description are not
used (the Lead's Enquiry Description is kept hidden).
Hidden, not deleted: the rest. The layout is set once; later changes in Customize Form are kept.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

from alantech_erp.setup.zoho_layout import field, set_layout, set_property

DOCTYPE = "Opportunity"
EXPECTED = "alt_expected_revenue"
EXPECTED_LABEL = "Expected Turnover"  # Zoho: Expected Revenue
EXPECTED_LOCKED = "eval:doc.alt_quotation"

CUSTOM_FIELDS = {
	DOCTYPE: [
		field("alt_deal_section", "Deal Information", "Section Break", "naming_series"),
		field("alt_next_step", "Next Step", "Data", "contact_person"),
		field(EXPECTED, EXPECTED_LABEL, "Currency", "probability", options="currency", read_only=1, no_copy=1),
		field("alt_description_section", "Description Information", "Section Break", "conversion_rate"),
		field("alt_internal_tab", "Internal Details", "Tab Break", "order_lost_reason"),
		field("alt_internal_section", "", "Section Break", "alt_internal_tab"),
	]
}
LAYOUT = (
	"alt_deal_section", "naming_series", "opportunity_owner", "title", "opportunity_from", "party_name", "opportunity_amount",
	"transaction_date", "expected_closing", "alt_pipeline", "sales_stage", "status", "probability", EXPECTED, "opportunity_type", "utm_source",
	"utm_campaign", "contact_person", "alt_next_step", "alt_forecast_category", "currency", "conversion_rate",
	"alt_quotation",
	"alt_description_section", "enquiry_description",
	"lost_detail_section", "lost_reasons", "order_lost_reason", "competitors",
	"contact_info",
	"primary_contact_section", "contact_email", "contact_mobile",
	"address_contact_section", "address_html", "column_break3", "contact_html",
	"alt_internal_tab",
	"alt_internal_section", "alt_sales_person", "company",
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

INTERNAL_FLAG = "alt_deal_no_internal_tab"
PROBABILITY_FLAG = "alt_deal_probability_read_only"
CAMPAIGN_FLAG = "alt_deal_campaign_of_campaign_source"
EXPECTED_FLAG = "alt_deal_expected_turnover_open_2"


def execute():
	"""after_migrate, after setup/zoho_crm_fields.py"""
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	first = not frappe.db.exists("Custom Field", f"{DOCTYPE}-{EXPECTED}")
	create_custom_fields(CUSTOM_FIELDS, update=False)
	_expected_turnover()
	_expected_open()
	_probability_read_only()
	_campaign_with_its_source()
	if not first:
		_no_internal_tab()
		return
	frappe.clear_cache(doctype=DOCTYPE)
	set_layout(DOCTYPE, LAYOUT, LABELS, DEPENDS, (), LAST)
	set_property(DOCTYPE, "title", "hidden", "0", "Check")
	set_property(DOCTYPE, "opportunity_from", "default", "Customer", "Text")
	set_property(DOCTYPE, "opportunity_owner", "default", "__user", "Text")
	frappe.clear_cache(doctype=DOCTYPE)
	_no_internal_tab()
	frappe.db.sql(
		f"update `tabOpportunity` set {EXPECTED} = ifnull(opportunity_amount, 0) * ifnull(probability, 0) / 100"
	)


def _expected_turnover():
	"""Sites that have the field by its first name; a name given in Customize Form is kept."""
	name = f"{DOCTYPE}-{EXPECTED}"
	if frappe.db.get_value("Custom Field", name, "label") == "Expected Revenue":
		frappe.db.set_value("Custom Field", name, "label", EXPECTED_LABEL)
		frappe.clear_cache(doctype=DOCTYPE)


def _expected_open():
	"""Once: read only by a condition instead of always (expected_is_open)."""
	if frappe.db.get_default(EXPECTED_FLAG):
		return
	from alantech_erp.setup.crm_field_help import HELP

	set_property(DOCTYPE, EXPECTED, "read_only", "0", "Check")
	set_property(DOCTYPE, EXPECTED, "read_only_depends_on", EXPECTED_LOCKED, "Code")
	if (frappe.get_meta(DOCTYPE).get_field(EXPECTED).description or "").startswith("Amount x Probability."):
		set_property(DOCTYPE, EXPECTED, "description", HELP[DOCTYPE][EXPECTED], "Small Text")
	frappe.db.set_default(EXPECTED_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _no_internal_tab():
	"""Once: Deal Date and Status (read only: it follows the stage and the quotation) are in Deal Information, and the
	tab Internal Details is hidden, the Quotation of the Deal moved out of it too. What is left there is filled by the
	system: company, sales person, amount in company currency, won date, amount and user."""
	if frappe.db.get_default(INTERNAL_FLAG):
		return
	order = [df.fieldname for df in frappe.get_meta(DOCTYPE).fields]
	for fieldname, after in (("transaction_date", "opportunity_amount"), ("status", "sales_stage"), ("alt_quotation", "conversion_rate")):
		if fieldname in order and after in order:
			order.remove(fieldname)
			order.insert(order.index(after) + 1, fieldname)
	set_property(DOCTYPE, None, "field_order", json.dumps(order), "Data")
	set_property(DOCTYPE, "status", "read_only", "1", "Check")
	set_property(DOCTYPE, "alt_internal_tab", "hidden", "1", "Check")
	set_property(DOCTYPE, "alt_internal_section", "hidden", "1", "Check")
	frappe.db.set_default(INTERNAL_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _campaign_with_its_source():
	"""Once: Campaign Source shows only with Lead Source Campaign. A campaign taken from the Lead or Quotation
	(sales/campaign.py) stays on the Deal while hidden, for the campaign results."""
	if frappe.db.get_default(CAMPAIGN_FLAG):
		return
	set_property(DOCTYPE, "utm_campaign", "depends_on", "eval:doc.utm_source=='Campaign'", "Code")
	frappe.db.set_default(CAMPAIGN_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


def _probability_read_only():
	"""Once: the probability is the Sales Stage's (CRM Settings > Deal Stages), nobody types it."""
	if frappe.db.get_default(PROBABILITY_FLAG):
		return
	set_property(DOCTYPE, "probability", "read_only", "1", "Check")
	frappe.db.set_default(PROBABILITY_FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)


# --- Opportunity (doc_events) ---
def expected(doc):
	return flt(flt(doc.get("opportunity_amount")) * flt(doc.get("probability")) / 100, 2)


def expected_is_open(doc) -> bool:
	"""The user may type it, in every stage, until the Deal has a Quotation: it follows that one. As EXPECTED_LOCKED."""
	return not doc.get("alt_quotation")


def set_expected(doc, method=None):
	"""onload and validate. A typed value is kept while the field is open; one that was not typed (it was Amount x
	Probability before too) goes on following them."""
	if not doc.meta.has_field(EXPECTED):
		return
	if expected_is_open(doc):
		if method == "onload":
			return
		value = flt(doc.get(EXPECTED), 2)
		before = doc.get_doc_before_save()
		if before:
			old = flt(before.get(EXPECTED), 2)
			if value != old or old != expected(before):
				return
		elif value:
			return
	doc.set(EXPECTED, expected(doc))


def on_change(doc, method=None):
	"""Also when the stage follows the quotation without a save (db_set)."""
	if doc.meta.has_field(EXPECTED) and not expected_is_open(doc) and flt(doc.get(EXPECTED), 2) != expected(doc):
		doc.set(EXPECTED, expected(doc))
		frappe.db.set_value(DOCTYPE, doc.name, EXPECTED, doc.get(EXPECTED), update_modified=False)
