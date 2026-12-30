# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The Sales Order form as Zoho CRM's Sales Order: its sections, fields, names and lists.

Zoho                                here
  Sales Order Owner, Subject          alt_sales_person, alt_subject
  Quote Name, Deal Name               alt_quotation, alt_deal (from the items' quotation)
  Customer No., Carrier, Status       alt_customer_no, alt_carrier, alt_order_status (sales/order_status.py)
  Purchase Order, Due Date            po_no (the client's LPO), delivery_date
  Account Name, Contact Name          customer, contact_person: with the addresses
  Ordered Items, totals, terms        as on the Quotation (setup/zoho_quotation.py)

Kept although Zoho has no such field: Order Type, the LPO date and attachment, and in Internal Details what
stores, accounts and the commission need. Zoho's typed Sales Commission is not used: commission comes from the
Sales Team (sales/commission.py). The layout is set once; later changes in Customize Form are kept.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cstr

from alantech_erp.sales.order_status import FIELD as STATUS_FIELD
from alantech_erp.sales.order_status import STATUSES, status_for
from alantech_erp.setup.zoho_layout import field, set_item_table, set_layout, set_property
from alantech_erp.setup.zoho_quotation import CARRIERS, subject_for

DOCTYPE = "Sales Order"
CARRIER = "Air Freight"  # Zoho's default on an order without a quotation

CUSTOM_FIELDS = {
	DOCTYPE: [
		field("alt_sales_person", "Sales Order Owner", "Link", "customer_section", options="Sales Person", read_only=1),
		field("alt_subject", "Subject", "Data", "alt_sales_person", reqd=1, in_global_search=1),
		field("alt_quotation", "Quote Name", "Link", "transaction_date", options="Quotation", read_only=1),
		field("alt_carrier", "Carrier", "Select", "alt_quotation", options="\n".join(("", *CARRIERS))),
		field(STATUS_FIELD, "Order Status", "Select", "alt_carrier", options="\n".join(("", *STATUSES)), read_only=1,
			no_copy=1, allow_on_submit=1, in_list_view=1, in_standard_filter=1),
		field("alt_order_column", "", "Column Break", "currency"),
		field("alt_deal", "Deal Name", "Link", "alt_order_column", options="Opportunity", read_only=1),
		field("alt_customer_no", "Customer No.", "Data", "delivery_date"),
		field("alt_address_column", "", "Column Break", "address_display"),
		field("alt_total_column", "", "Column Break", "base_in_words"),
		field("alt_description_section", "Description Information", "Section Break", "terms"),
		field("alt_description", "Description", "Small Text", "alt_description_section"),
		field("alt_internal_section", "Company and Stock", "Section Break", "more_info"),
		field("alt_internal_column", "", "Column Break", "amended_from"),
	]
}

LAYOUT = (
	"alt_approval_band", "workflow_state",
	"customer_section", "naming_series", "alt_sales_person", "alt_subject", "order_type", "transaction_date",
	"alt_quotation", "alt_carrier", STATUS_FIELD, "currency",
	"alt_order_column", "alt_deal", "delivery_date", "po_no", "po_date", "alt_lpo_attachment", "alt_customer_no",
	"conversion_rate",
	"billing_address_column", "customer", "customer_name", "customer_address", "address_display",
	"alt_address_column", "contact_person", "shipping_address_name", "shipping_address",
	"items_section", "scan_barcode", "last_scanned_warehouse", "items",
	"taxes_section", "taxes_and_charges", "taxes",
	"totals_section", "apply_discount_on", "base_total", "base_discount_amount", "base_grand_total",
	"base_rounding_adjustment", "base_rounded_total", "base_in_words",
	"alt_total_column", "total", "additional_discount_percentage", "discount_amount", "total_taxes_and_charges",
	"rounding_adjustment", "grand_total", "rounded_total", "in_words",
	"sec_tax_breakup", "other_charges_calculation", "item_wise_tax_details",
	"packing_list", "packed_items",
	"terms_section_break", "tc_name", "terms",
	"alt_description_section", "alt_description",
	"more_info",
	"alt_internal_section", "company", "set_warehouse", "reserve_stock", "amended_from",
	"alt_internal_column", "status", "per_delivered", "per_billed", "advance_paid",
	"accounting_dimensions_section", "cost_center", "dimension_col_break", "project",
	"col_break46", "company_address", "company_address_display",
	"payment_terms_section", "payment_terms_template", "payment_schedule",
	"sales_team_section_break", "sales_partner", "amount_eligible_for_commission", "commission_rate", "total_commission",
	"section_break1", "sales_team",
)

LABELS = {
	"customer_section": "Sales Order Information",
	"transaction_date": "Order Date",
	"delivery_date": "Due Date",
	"po_no": "Purchase Order",
	"po_date": "Purchase Order Date",
	"billing_address_column": "Address and Contact",
	"contact_person": "Contact Name",
	"customer_address": "Billing Address",
	"address_display": "Billing Address Details",
	"shipping_address_name": "Shipping Address",
	"shipping_address": "Shipping Address Details",
	"items_section": "Order Information",
	"items": "Ordered Items",
	"taxes_section": "Tax",
	"totals_section": "Total",
	"total": "Sub Total",
	"additional_discount_percentage": "Discount (%)",
	"discount_amount": "Discount",
	"total_taxes_and_charges": "Tax",
	"rounding_adjustment": "Adjustment",
	"tc_name": "Terms Template",
	"terms": "Terms and Conditions",
	"more_info": "Internal Details",
}
DEPENDS = {
	"customer_name": "eval:doc.customer_name && doc.customer_name!=doc.customer",  # not the Customer again
	"alt_quotation": "eval:doc.alt_quotation",
	"alt_deal": "eval:doc.alt_deal",
	"payment_schedule": "eval:doc.payment_terms_template || (doc.payment_schedule || []).length",
}
HIDDEN_IN_LAYOUT = ("scan_barcode", "apply_discount_on")
LAST = ("proforma_tab", "proforma_html", "connections_tab")

ITEM_HIDDEN = (
	"margin_type", "margin_rate_or_amount", "rate_with_margin", "base_rate_with_margin", "distributed_discount_amount",
	"mapped_additional_discount_amount", "is_free_item", "grant_commission", "drop_ship_section", "item_weight_details",
	"inter_transfer_reference_section", "shopping_cart_section", "section_break_63",
)
ITEM_PROPERTIES = (
	("item_code", "label", "Product Name", "Data"),
	("price_list_rate", "label", "List Price", "Data"),
	("price_list_rate", "in_list_view", "1", "Check"),
	("price_list_rate", "columns", "2", "Int"),
	("price_list_rate", "read_only", "0", "Check"),
	("rate", "label", "Rate after Discount", "Data"),
	("rate", "in_list_view", "0", "Check"),
	("delivery_date", "label", "Due Date", "Data"),
	("delivery_date", "in_list_view", "0", "Check"),  # taken from the order's Due Date
)


def execute():
	"""after_migrate, after setup/zoho_quotation.py"""
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	first = not frappe.db.exists("Custom Field", f"{DOCTYPE}-alt_subject")
	create_custom_fields(CUSTOM_FIELDS, update=False)
	if not first:
		return
	frappe.clear_cache(doctype=DOCTYPE)
	set_layout(DOCTYPE, LAYOUT, LABELS, DEPENDS, HIDDEN_IN_LAYOUT, LAST)
	# Zoho: Sub Total less Discount, then Tax. Orders made before keep theirs
	set_property(DOCTYPE, "apply_discount_on", "default", "Net Total", "Text")
	set_item_table("Sales Order Item", ITEM_HIDDEN, ITEM_PROPERTIES)
	for doctype in (DOCTYPE, "Sales Order Item"):
		frappe.clear_cache(doctype=doctype)
	_old_orders()


def _old_orders():
	"""Subject, Order Status, Quote and Deal of the orders made before; the Carrier stays empty."""
	for name in frappe.get_all(DOCTYPE, filters={"alt_subject": ["is", "not set"]}, pluck="name"):
		doc = frappe.get_doc(DOCTYPE, name)
		fill(doc)
		values = {f: doc.get(f) for f in ("alt_subject", "alt_quotation", "alt_deal", "alt_sales_person")}
		frappe.db.set_value(DOCTYPE, name, {**values, STATUS_FIELD: status_for(doc)}, update_modified=False)


def fill(doc):
	"""From the order's quotation: Quote, Deal, Subject and Carrier."""
	from alantech_erp.sales.hierarchy import sales_person_of_user

	quotation = next((row.prevdoc_docname for row in doc.get("items") or [] if row.get("prevdoc_docname")), None)
	quote = frappe._dict()
	if quotation:
		quote = frappe.db.get_value("Quotation", quotation, ["name", "opportunity", "alt_subject", "alt_carrier"], as_dict=True) or quote
	doc.alt_quotation = quote.name
	doc.alt_deal = quote.opportunity
	if not cstr(doc.get("alt_subject")).strip():
		doc.alt_subject = quote.alt_subject or subject_for(doc)
	person = sales_person_of_user(doc.owner or frappe.session.user)
	if person:
		doc.alt_sales_person = person.name
	return quote


# --- Sales Order (doc_events) ---
def before_validate(doc, method=None):
	if not doc.meta.has_field("alt_subject"):
		return
	quote = fill(doc)
	if doc.is_new() and not doc.get("amended_from") and not doc.get("alt_carrier"):
		doc.alt_carrier = quote.alt_carrier or CARRIER
