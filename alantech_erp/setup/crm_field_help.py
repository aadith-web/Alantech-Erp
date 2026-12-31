# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Help text (description) of the CRM fields whose name alone does not tell what to enter or who fills them. An info
icon beside the label opens it, as on ERPNext's own Billing Currency; in the rows of a table it is a tooltip
(alantech_branding helpTooltip.js), and the fields that had a text before get the icon too.
Fields whose scripts write under them (number not valid, GSTIN status, exchange rate) are left out: SCRIPTED.

Only fields without a description get one, once: a text set in Customize Form, by ERPNext or by the field itself is kept,
and one that is removed or changed later is not put back. To add texts later, raise VERSION: the new fields are filled,
those done before (DONE) are left alone.
"""

import json

import frappe

from alantech_erp.setup.zoho_layout import set_property

VERSION = "2"
FLAG = "alt_crm_field_help"
DONE = "alt_crm_field_help_done"
ICON = "show_description_on_click"  # the info icon beside the label; a click opens the text

SCRIPTED = {
	"Lead": ("mobile_no", "whatsapp_no"),
	"Customer": ("alt_tax_type", "gstin", "pan"),
	"Address": ("gstin",),
	"Opportunity": ("conversion_rate",),
	"Quotation": ("conversion_rate",),
	"Sales Order": ("conversion_rate", "reserve_stock"),
}
# texts reworded since: replaced where the old one is still there
OLD = {("Quotation", "opportunity"): "Deal of this quotation. Filled when you use Create Deal."}
NO_ICON = ("Check", "Section Break", "Column Break", "Tab Break", "HTML", "Button", "Table", "Table MultiSelect")

_LEAD_SOURCE = "How the client first came to us, e.g. Reference, Exhibition, Website contact."
_CARRIER = "How the goods will be sent to the client."
_CONTACT = "The person at the client's side for this document."

_TOTALS = {
	"taxes_and_charges": "Pick the GST or VAT template; it fills the tax rows below.",
	"total": "Total of all items after the item discounts, before the overall discount and tax.",
	"additional_discount_percentage": "Extra discount on the whole document. The discount of a single item is entered in its row.",
	"discount_amount": "Extra discount on the whole document as an amount. Filled from Discount (%) when that is entered.",
	"rounding_adjustment": "Small difference added or removed to round the grand total.",
	"grand_total": "Amount the client pays: Sub Total - Discount + Tax.",
	"tc_name": "Pick a template to fill the Terms and Conditions below.",
	"payment_terms_template": "Splits the total into payments with due dates (see Payment Schedule).",
	"payment_schedule": "Each payment the client has to make: its share, amount and due date.",
	"company_address": "Our own address on the document. For GST it also gives our GSTIN.",
	"place_of_supply": "State where the goods or service are supplied. Same state as ours: CGST + SGST; another state: IGST.",
	"currency": "Currency the client is quoted and billed in.",
	"shipping_address_name": "Where the goods are delivered. Leave as the billing address if it is the same.",
	"contact_person": _CONTACT,
}

_ITEM = {
	"gst_hsn_code": "GST code of the product. Filled from the Item.",
	"uom": "Unit you sell in, e.g. Nos, Set, Metre.",
	"stock_uom": "Unit the item is kept in stock in.",
	"conversion_factor": "How many stock units are in one selling unit, e.g. 1 Box = 10 Nos: 10.",
	"stock_qty": "Quantity x UOM Conversion Factor.",
	"price_list_rate": "Price of one unit before discount.",
	"discount_percentage": "Discount on this item only.",
	"discount_amount": "Discount on one unit of this item, not on the whole row.",
	"rate": "Price of one unit after the item discount.",
	"amount": "Quantity x Rate after Discount.",
	"net_rate": "Price of one unit after the overall discount too, without tax.",
	"net_amount": "Row amount after the overall discount too, without tax.",
	"item_tax_template": "Only when this item has another tax rate than the rest of the document.",
}

HELP = {
	"Lead": {
		"enquiry_description": "What the client asked for: product, capacity, site and any special need.",
		"job_title": "The person's position in the company, e.g. Purchase Manager.",
		"lead_owner": "User who follows up this lead.",
		"status": "Where the follow-up stands. Quotation, Lost Quotation, Deal and Converted are set by the system.",
		"qualification_status": "Set by the system: Qualified when the client accepts a quotation.",
		"qualified_by": "User who created the quotation the client accepted.",
		"qualified_on": "Date the client accepted the quotation.",
		"email_id": "Must not be used by another lead or customer.",
		"phone": "Office or landline number.",
		"company_name": "Organisation the person works for. Leave empty for an individual.",
		"industry": "Business the client is in. Copied to the customer.",
		"territory": "Sales region of the client. Copied to the customer.",
		"annual_revenue": "Client's approximate yearly turnover, if known.",
		"utm_source": _LEAD_SOURCE,
		"utm_campaign": "Marketing campaign that brought this lead, if any. Used in the campaign results.",
		"utm_medium": "Channel the enquiry came through, e.g. Email, Phone, Social Media.",
		"country": "Sets the phone country code. Outside India, the customer becomes Overseas.",
	},
	"Customer": {
		"customer_type": "Company: an organisation. Individual: a single person.",
		"customer_group": "Type of customer, used to group reports and price rules.",
		"territory": "Sales region of the customer, used in reports and targets.",
		"industry": "Business the customer is in. Filled from the lead.",
		"alt_credit_limit": "Highest unpaid amount allowed. Above it, new orders and invoices are blocked. Empty: the limit of the Customer Group or company.",
		"alt_overdue_limit": "Highest amount allowed past its due date before new invoices are blocked.",
		"alt_bypass_credit_check": "Tick to allow Sales Orders above the credit limit. Delivery and invoice are still checked.",
		"tax_id": "Tax number of an overseas customer, e.g. TRN in the UAE.",
		"account_manager": "User from our team who looks after this customer.",
		"lead_name": "The lead this customer was created from.",
		"gst_category": "Registered Regular: has a GSTIN. Unregistered: no GSTIN. Overseas: outside India.",
	},
	"Contact": {
		"designation": "The person's position, e.g. Purchase Manager.",
		"department": "Department the person works in at the client.",
		"is_primary_contact": "Main person of this customer; used first in quotations and orders.",
		"unsubscribed": "Tick if this person must not get newsletters and bulk emails.",
		"sync_with_google_contacts": "Copies this contact to the Google account chosen in Google Contacts.",
		"alt_contact_rows": "Add one row for each email or number. Mark the main one as Is Primary.",
	},
	"Contact Email Number": {
		"phone": "With country code, e.g. +91 98470 12345.",
		"is_primary": "The main email and number, shown on the customer and used in documents.",
	},
	"Address": {
		"address_type": "Billing: printed on invoices. Shipping: where the goods are delivered.",
		"address_title": "Name of the customer or place, used to name this address.",
		"tax_category": "Only when this address needs another tax template than the customer.",
		"is_primary_address": "Tick to use this address first for billing.",
		"is_shipping_address": "Tick to use this address first for delivery.",
		"gst_category": "Registered Regular: has a GSTIN. Unregistered: no GSTIN. Overseas: outside India.",
	},
	"Opportunity": {
		"opportunity_owner": "User responsible for this deal.",
		"title": "Short name to recognise the deal. Left empty, it takes the customer's name.",
		"opportunity_amount": "Expected value of the deal. Filled from the quotation when the deal is created from one.",
		"transaction_date": "Date the deal was started.",
		"expected_closing": "Date you expect the client to decide.",
		"alt_pipeline": "Business line this deal belongs to.",
		"sales_stage": "How far the deal has come. It also sets Probability, Status and Forecast Category.",
		"status": "Set by the system from the Sales Stage and the quotation.",
		"probability": "Chance of winning. Set from the Sales Stage.",
		"alt_expected_revenue": "Amount x Probability. You can change it while the deal has no quotation.",
		"opportunity_type": "What the client needs: Sales, Support or Maintenance.",
		"utm_source": _LEAD_SOURCE,
		"utm_campaign": "Marketing campaign that brought this deal. Used in the campaign results.",
		"contact_person": _CONTACT,
		"alt_next_step": "The next thing to do, e.g. Send revised price by Monday.",
		"currency": "Currency of the deal amount.",
		"lost_reasons": "Why the client did not buy.",
		"order_lost_reason": "More details about why the deal was lost.",
		"competitors": "Who else quoted for, or won, this deal.",
	},
	"Quotation": {
		**_TOTALS,
		"alt_sales_person": "Salesperson of this quotation.",
		"alt_subject": "Short title of the offer, e.g. 5 KLD RO plant.",
		"alt_quote_stage": "While the client has the quotation you can pick Negotiation, Final offer submission or On Hold. The rest is set by the system.",
		"alt_team": "Alantech office that handles this quotation.",
		"alt_carrier": _CARRIER,
		"opportunity": "Deal of this quotation. Filled by the system with the customer's running deal.",
		"valid_till": "Last date the client can accept this price.",
		"alt_delivery_period": "Delivery time promised to the client, e.g. 6 to 8 weeks from order.",
		"alt_payment_terms": "Payment terms in words. Due dates and amounts come from Payment Terms Template.",
		"alt_description": "Any other note about this quotation.",
		"amended_from": "The earlier version this quotation replaces.",
		"alt_estimation": "Estimation the prices come from.",
		"alt_rejection_remarks": "Reason given by the approver.",
		"lost_reasons": "Why the client did not accept.",
		"competitors": "Who else quoted to this client.",
		"order_lost_reason": "More details about why the quotation was lost.",
		"alt_lost_as": "How the deal was closed: lost, lost to a competitor, or cancelled by the client.",
	},
	"Quotation Item": _ITEM,
	"Sales Order": {
		**_TOTALS,
		"alt_sales_person": "Salesperson of this order.",
		"alt_subject": "Short title of the order, e.g. 5 KLD RO plant.",
		"order_type": "Kind of sale. Used in the sales reports.",
		"alt_quotation": "Quotation this order was made from.",
		"alt_carrier": _CARRIER,
		"alt_order_status": "Set by the system. Created: draft. Approved: submitted. Delivered: all items delivered.",
		"alt_deal": "Deal this order belongs to.",
		"delivery_date": "Date the goods must reach the client.",
		"po_no": "The client's LPO number. Needed to submit the order.",
		"po_date": "Date on the client's LPO. Needed to submit the order.",
		"alt_description": "Any other note about this order.",
		"set_warehouse": "Fills this warehouse in all item rows.",
		"status": "Shows what is still open: delivery, billing or both.",
		"advance_paid": "Money received for this order before the invoice.",
	},
	"Sales Order Item": {
		**_ITEM,
		"delivery_date": "Date this item must reach the client.",
		"warehouse": "Warehouse this item is delivered from.",
		"blanket_order": "Long term agreement with a fixed price, if there is one.",
		"actual_qty": "Quantity now in the source warehouse.",
		"company_total_stock": "Quantity now in all warehouses of the company.",
		"projected_qty": "Stock expected after the open orders and purchases.",
		"valuation_rate": "What one unit costs us.",
		"gross_profit": "Net amount less our cost.",
	},
	"Estimation": {
		"capacity": "Size of the plant, e.g. 5 with the unit KLD.",
		"capacity_uom": "Unit of the capacity, e.g. KLD or m3/hr.",
		"no_of_trains": "How many identical plants the client needs. The selling price is multiplied by it.",
		"sections": "Main parts of the plant. Each has its own cost, margin and selling price.",
		"expenses": "Costs that are not material: manpower, transport, travel.",
		"total_item_cost": "Cost of all items with the Transport Add-on.",
		"contingency_pct": "Extra % of the total cost kept for unexpected expenses.",
		"financing_pct": "Interest or bank cost as % of the total cost.",
		"include_financing": "Tick to include the financing cost in the price.",
		"cost_price": "Our full cost: Total Cost + Contingencies, and Financing Cost if ticked.",
		"margin_basis": "Cost 100 and 20%: Markup on Cost gives 120, Margin on Selling Price gives 125.",
		"profit_pct": "Margin for all sub assemblies without their own margin.",
		"round_to": "Rounds each section's price to the nearest 100, 1000 and so on.",
		"sales_commission_pct": "Commission as % of the selling price. It reduces the profit, not the price.",
		"profit_amount": "Selling Price per Train less cost and commission.",
		"optional_price": "Price of the parts marked Optional. Not included in the selling price.",
		"grand_selling_price": "Selling Price per Train x No. of Trains.",
	},
	"Estimation Section": {
		"cost_type": "What kind of cost this part is.",
		"pricing_mode": "Included: in the plant price. Separate Line: own line in the quotation. Optional: left out of the total.",
		"override_margin": "Tick to use another margin for this part than the main Margin %.",
		"margin_pct": "Margin of this part only.",
		"include_in_offer": "Tick to describe this part in the Technical Offer.",
	},
	"Estimation Item": {
		"section": "Sub assembly this item belongs to.",
		"moc": "Material of construction, e.g. SS316, FRP, UPVC.",
		"type_model": "Type or model number of the item.",
		"addon_pct": "Freight and handling as % of this row's amount.",
		"unit_cost": "What one unit costs us, not the selling price.",
	},
	"Sales Activity": {
		"priority": "How urgent this is.",
		"reference_name": "The lead, customer or deal this activity is about.",
		"contact_person": "Person at the client you call or meet.",
		"activity_owner": "User who does this activity.",
		"ends_on": "When the call or meeting ends.",
		"follow_up_done": "Tick when the follow-up is finished; the reminder stops.",
		"previous_activity": "The earlier activity this one follows.",
		"call_direction": "Whether we called the client or the client called us.",
		"attendees": "People from our team who join.",
		"location": "Place of the meeting, or the link of an online meeting.",
	},
	"Campaign": {
		"alt_campaign_owner": "User who runs this campaign.",
		"alt_budget": "Amount planned for this campaign.",
		"alt_costs": "Add a row for each amount spent.",
		"campaign_schedules": "Emails sent automatically, and after how many days.",
	},
	"UTM Campaign": {
		"slug": "Short name used in web links (utm_campaign).",
		"crm_campaign": "The Campaign with the budget, cost and results.",
	},
	"UTM Source": {"slug": "Short name used in web links (utm_source)."},
	"Industry Type": {"alt_color": "Colour of this industry in the lists."},
	"Sales Stage": {
		"alt_forecast_category": "How a deal in this stage counts in the forecast. Omitted: not counted.",
	},
	"CRM Settings": {
		"campaign_naming_by": "Campaign Name: the name you type is the ID. Naming Series: the ID is a number.",
		"allow_lead_duplication_based_on_emails": "Tick to allow more than one lead with the same email.",
		"auto_creation_of_contact": "Tick to create a Contact when a lead is saved.",
		"enable_opportunity_creation_from_contact_us": "Tick to create a deal from the website's Contact Us form.",
		"default_valid_till": "Days a new quotation is valid. Fills Valid Until.",
	},
}


def execute():
	"""after_migrate, after the setup of the forms"""
	if frappe.db.get_default(FLAG) == VERSION:
		return
	done = set(json.loads(frappe.db.get_default(DONE) or "[]"))
	for doctype, texts in HELP.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		meta = frappe.get_meta(doctype)
		for fieldname, text in texts.items():
			df = meta.get_field(fieldname)
			key = f"{doctype}.{fieldname}"
			if df and df.description and df.description == OLD.get((doctype, fieldname)):
				set_property(doctype, fieldname, "description", text, "Small Text")
			if not df or key in done:
				continue
			if not df.description:
				set_property(doctype, fieldname, "description", text, "Small Text")
			done.add(key)
		frappe.clear_cache(doctype=doctype)
		_icons(doctype, done)
	frappe.db.set_default(DONE, json.dumps(sorted(done)))
	frappe.db.set_default(FLAG, VERSION)


def _icons(doctype, done):
	meta = frappe.get_meta(doctype)
	if meta.istable:
		return
	for df in meta.fields:
		key = f"{doctype}.{df.fieldname}:icon"
		if key in done or not df.description or df.fieldtype in NO_ICON or df.fieldname in SCRIPTED.get(doctype, ()):
			continue
		if not df.get(ICON):
			set_property(doctype, df.fieldname, ICON, "1", "Check")
		done.add(key)
	frappe.clear_cache(doctype=doctype)
