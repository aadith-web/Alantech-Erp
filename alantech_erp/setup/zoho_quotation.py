# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The Quotation form as Zoho CRM's Quote: its sections, fields, names and lists, in its order.

Zoho                               here
  Quote Owner, Quote Date            alt_sales_person, transaction_date
  Subject, Quote Stage, Teams,       alt_subject, alt_quote_stage (sales/quote_stage.py), alt_team,
  Carrier, Quote Reference No        alt_carrier, alt_quote_reference
  Deal Name                          opportunity: read only, filled by Create Deal, or from the Estimation or
                                     earlier quotation it is made from
  Account Name, Contact Name         party_name (Customer), contact_person: with the addresses, not above
  Quoted Items: List Price, Discount price_list_rate, discount_percentage
  Sub Total, Discount, Tax,          total, discount_amount, total_taxes_and_charges,
  Adjustment, Grand Total            rounding_adjustment, grand_total
  Delivery Period, Payment Terms,    alt_delivery_period, alt_payment_terms, alt_description
  Description

What Zoho does not have but the approval, costing, tax and accounts need is in the Internal Details tab. All
other ERPNext fields are hidden, not deleted. Fields of other apps (India Compliance) and of the site stay.

The layout is set once, when the fields are made; later changes in Customize Form are kept.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cstr

from alantech_erp.sales.quote_stage import FIELD as STAGE_FIELD
from alantech_erp.sales.quote_stage import STAGES, stage_for
from alantech_erp.setup.zoho_layout import field as _field
from alantech_erp.setup.zoho_layout import set_item_table, set_layout
from alantech_erp.setup.zoho_layout import set_property as _set

TEAMS = ("Alantech India", "Alantech Middle East", "Tanzania", "Kenya")
CARRIERS = ("FedEX", "UPS", "Air Freight", "Sea Freight", "By Road", "Aramex", "DHL", "BlueDart")
# as in Zoho, for a new quotation only (not a default of the field: old quotations would get it too)
NEW_VALUES = {"alt_team": "Alantech India", "alt_carrier": "Sea Freight"}


CUSTOM_FIELDS = {
	"Quotation": [
		_field("alt_subject", "Subject", "Data", "transaction_date", reqd=1, in_global_search=1),
		_field(STAGE_FIELD, "Quote Stage", "Select", "alt_subject", options="\n".join(("", *STAGES)), allow_on_submit=1,
			no_copy=1, in_list_view=1, in_standard_filter=1),
		_field("alt_team", "Teams", "Select", STAGE_FIELD, options="\n".join(("", *TEAMS)), in_standard_filter=1),
		_field("alt_carrier", "Carrier", "Select", "alt_team", options="\n".join(("", *CARRIERS))),
		_field("alt_quote_column", "", "Column Break", "currency"),
		_field("alt_quote_reference", "Quote Reference No", "Data", "party_name"),
		_field("alt_total_column", "", "Column Break", "base_in_words"),
		_field("alt_delivery_period", "Delivery Period", "Small Text", "terms"),
		_field("alt_payment_terms", "Payment Terms", "Small Text", "alt_delivery_period"),
		_field("alt_description_section", "Description Information", "Section Break", "alt_payment_terms"),
		_field("alt_description", "Description", "Small Text", "alt_description_section"),
		_field("alt_internal_section", "Company and Approver", "Section Break", "more_info_tab"),
		_field("alt_internal_column", "", "Column Break", "amended_from"),
	]
}

LAYOUT = (
	"workflow_state",
	"customer_section", "naming_series", "alt_sales_person", "transaction_date", "alt_subject", STAGE_FIELD, "alt_team",
	"alt_carrier", "currency",
	"alt_quote_column", "opportunity", "valid_till", "alt_quote_reference", "conversion_rate",
	"billing_address_section", "quotation_to", "party_name", "customer_name", "customer_address", "address_display",
	"col_break98", "contact_person", "shipping_address_name", "shipping_address",
	"items_section", "scan_barcode", "last_scanned_warehouse", "items",
	"taxes_section", "taxes_and_charges", "taxes",
	"totals", "apply_discount_on", "base_total", "base_discount_amount", "base_grand_total",
	"base_rounding_adjustment", "base_rounded_total", "base_in_words",
	"alt_total_column", "total", "additional_discount_percentage", "discount_amount", "total_taxes_and_charges",
	"rounding_adjustment", "grand_total", "rounded_total", "in_words",
	"sec_tax_breakup", "other_charges_calculation", "item_wise_tax_details",
	"terms_section_break", "tc_name", "terms", "alt_delivery_period", "alt_payment_terms",
	"alt_description_section", "alt_description", "enquiry_description",
	"more_info_tab",
	"alt_internal_section", "company", "amended_from",
	"alt_internal_column", "alt_sales_manager", "alt_estimation", "alt_technical_offer",
	"company_address_section", "company_address", "company_address_display",
	"payment_schedule_section", "payment_terms_template", "payment_schedule",
	"alt_approval_section", "alt_approval_level", "alt_approval_band", "alt_rejection_remarks", "alt_rejected_by",
	"lost_reasons_section", "lost_reasons", "competitors", "column_break_117", "order_lost_reason", "alt_lost_as",
)

LABELS = {
	"customer_section": "Quote Information",
	"alt_sales_person": "Quote Owner",
	"transaction_date": "Quote Date",
	"opportunity": "Deal Name",
	"valid_till": "Valid Until",
	"contact_person": "Contact Name",
	"billing_address_section": "Address and Contact",
	"customer_address": "Billing Address",
	"address_display": "Billing Address Details",
	"shipping_address_name": "Shipping Address",
	"shipping_address": "Shipping Address Details",
	"items_section": "Order Information",
	"items": "Quoted Items",
	"taxes_section": "Tax",
	"totals": "Total",
	"total": "Sub Total",
	"additional_discount_percentage": "Discount (%)",
	"discount_amount": "Discount",
	"total_taxes_and_charges": "Tax",
	"rounding_adjustment": "Adjustment",
	"terms": "Terms and Conditions",
	"tc_name": "Terms Template",
	"more_info_tab": "Internal Details",
	"payment_schedule_section": "Payment Schedule",
}
# shown in the layout only when they say something
DEPENDS = {
	"quotation_to": "eval:doc.quotation_to!='Customer'",
	"customer_name": "eval:doc.customer_name && doc.customer_name!=doc.party_name",  # not the Customer again
	"enquiry_description": "eval:doc.enquiry_description",
	"lost_reasons_section": "eval:doc.status=='Lost'",
	"payment_schedule": "eval:doc.payment_terms_template || (doc.payment_schedule || []).length",
}
HIDDEN_IN_LAYOUT = ("scan_barcode", "apply_discount_on")

ITEM_HIDDEN = (
	"is_free_item", "is_alternative", "margin_type", "margin_rate_or_amount", "rate_with_margin",
	"base_rate_with_margin", "distributed_discount_amount", "mapped_additional_discount_amount", "available_quantity_section",
	"section_break_43", "item_weight_details", "reference", "item_balance", "shopping_cart_section", "section_break_61",
)
ITEM_PROPERTIES = (
	("item_code", "label", "Product Name", "Data"),
	("price_list_rate", "label", "List Price", "Data"),
	("price_list_rate", "in_list_view", "1", "Check"),
	("price_list_rate", "columns", "2", "Int"),
	("price_list_rate", "read_only", "0", "Check"),
	("rate", "label", "Rate after Discount", "Data"),
	("rate", "in_list_view", "0", "Check"),  # makes room for Amount
)


def execute():
	"""after_migrate"""
	if not frappe.db.exists("DocType", "Quotation"):
		return
	first = not frappe.db.exists("Custom Field", "Quotation-alt_subject")
	create_custom_fields(CUSTOM_FIELDS, update=False)
	_deal_read_only()
	if not first:
		return
	frappe.clear_cache(doctype="Quotation")
	_layout()
	_items()
	for doctype in ("Quotation", "Quotation Item"):
		frappe.clear_cache(doctype=doctype)
	_old_quotations()


def _layout():
	set_layout("Quotation", LAYOUT, LABELS, DEPENDS, HIDDEN_IN_LAYOUT)
	_set("Quotation", "quotation_to", "default", "Customer", "Text")
	# Zoho: Sub Total less Discount, then Tax. Quotations made before keep theirs
	_set("Quotation", "apply_discount_on", "default", "Net Total", "Text")
	_set("Quotation", "sec_tax_breakup", "collapsible", "1", "Check")
	_set("Quotation", "terms_section_break", "collapsible", "0", "Check")


def _deal_read_only():
	"""Once, also where the layout was set before (there it could be picked)."""
	flag = "alt_quotation_deal_read_only"
	if frappe.db.get_default(flag):
		return
	_set("Quotation", "opportunity", "read_only", "1", "Check")
	frappe.db.set_default(flag, "1")
	frappe.clear_cache(doctype="Quotation")


def _items():
	set_item_table("Quotation Item", ITEM_HIDDEN, ITEM_PROPERTIES)


def _old_quotations():
	"""Subject and Quote Stage of the quotations made before; Teams and Carrier stay empty."""
	for name in frappe.get_all("Quotation", filters={"alt_subject": ["is", "not set"]}, pluck="name"):
		doc = frappe.get_doc("Quotation", name)
		frappe.db.set_value(
			"Quotation", name, {"alt_subject": subject_for(doc), STAGE_FIELD: stage_for(doc)}, update_modified=False
		)


def subject_for(doc) -> str:
	"""As the sales team writes it in Zoho: "Offer for <product>"."""
	item = next((cstr(row.item_name or row.item_code).strip() for row in doc.get("items") or [] if row.item_name or row.item_code), "")
	return (_("Offer for {0}").format(item) if item else _("Quotation for {0}").format(doc.customer_name or doc.party_name or ""))[:140]


# --- Quotation (doc_events) ---
def before_validate(doc, method=None):
	"""Made from an Estimation, a Technical Offer or by the API: Subject, Teams and Carrier are filled."""
	if not doc.meta.has_field("alt_subject"):
		return
	if not cstr(doc.get("alt_subject")).strip():
		doc.alt_subject = subject_for(doc)
	if doc.is_new() and not doc.get("amended_from"):
		for fieldname, value in NEW_VALUES.items():
			if not doc.get(fieldname):
				doc.set(fieldname, value)


def validate(doc, method=None):
	"""The Deal picked in Deal Name is one of this customer."""
	if doc.docstatus or not doc.opportunity or not doc.has_value_changed("opportunity"):
		return
	deal = frappe.db.get_value("Opportunity", doc.opportunity, ["opportunity_from", "party_name"], as_dict=True)
	if not deal or (deal.opportunity_from, deal.party_name) == (doc.quotation_to, doc.party_name):
		return
	if deal.opportunity_from == "Lead" and doc.quotation_to == "Customer":
		if frappe.db.get_value("Customer", doc.party_name, "lead_name") == deal.party_name:
			return
	frappe.throw(
		_("Deal {0} is for {1}, not {2}.").format(
			frappe.bold(doc.opportunity), frappe.bold(deal.party_name), frappe.bold(doc.party_name)
		),
		title=_("Wrong Deal"),
	)
