# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Address and phone problems of the customer, told while a Quotation, Sales Order, Delivery Note or Sales
Invoice is being filled in (public/js/party_check.js), not only when it is saved or submitted.

The checks at saving and submitting stay as they are (sales/customer.py check_tax_details, ERPNext): this
only says beforehand what they will find.

  stops   the document cannot be saved, go for approval (Quotation) or be confirmed (Sales Order)
  notes   worth correcting, stops nothing
"""

import frappe
from frappe import _
from frappe.utils import cstr, escape_html, validate_phone_number

PARTY_FIELD = {"Quotation": "party_name", "Sales Order": "customer", "Delivery Note": "customer", "Sales Invoice": "customer"}


def _linked(parenttype, party_type, party):
	return set(
		frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": parenttype, "link_doctype": party_type, "link_name": party},
			pluck="parent",
		)
	)


def _phone_problems(party_type, party, contact_person, mobile, phone):
	"""(stops, notes)"""
	from alantech_erp.sales.customer_unique import new_tab_link
	from alantech_erp.setup.employee_validation import check_mobile_number

	stops, notes = [], []
	# Frappe refuses such a number when the document is saved
	for number in dict.fromkeys(n for n in (mobile, phone) if n):
		if not validate_phone_number(number):
			stops.append(_("{0} is not a valid phone number.").format(frappe.bold(escape_html(number))))
	if stops:
		return stops, notes

	if contact_person:
		source = _("Contact {0}").format(new_tab_link("Contact", contact_person, escape_html(contact_person)))
	else:
		mobile = mobile or frappe.db.get_value(party_type, party, "mobile_no")
		source = f"{_(party_type)} {new_tab_link(party_type, party, escape_html(party))}"
	if not (mobile or phone):
		notes.append(_("{0} has no phone number.").format(source))
	elif mobile:
		error = check_mobile_number(mobile)
		if error:
			notes.append(f"{source}: {error}")
	return stops, notes


def _address_problems(party_type, party, billing, shipping, contact_person):
	"""(stops, notes)"""
	stops, notes = [], []
	addresses = _linked("Address", party_type, party)
	# ERPNext refuses these when the document is saved
	for address, label in ((billing, _("Billing address")), (shipping, _("Shipping address"))):
		if address and address not in addresses:
			stops.append(_("{0} {1} does not belong to this customer.").format(label, frappe.bold(escape_html(address))))
	if contact_person and contact_person not in _linked("Contact", party_type, party):
		stops.append(_("Contact {0} does not belong to this customer.").format(frappe.bold(escape_html(contact_person))))
	if not addresses:
		notes.append(_("The customer has no address."))
	elif not billing:
		notes.append(_("No billing address is selected (Address & Contact tab)."))
	return stops, notes


@frappe.whitelist()
def get_party_problems(
	doctype: str,
	party: str,
	party_type: str = "Customer",
	customer_address: str | None = None,
	shipping_address_name: str | None = None,
	contact_person: str | None = None,
	contact_mobile: str | None = None,
	contact_phone: str | None = None,
):
	"""{"title", "stops": [html], "notes": [html]} for the form; nothing for a customer the user may not read."""
	if doctype not in PARTY_FIELD or party_type not in ("Customer", "Lead") or not frappe.db.exists(party_type, party):
		return {}
	if not frappe.has_permission(party_type, "read", party):
		return {}

	stops, notes = _phone_problems(party_type, party, contact_person, cstr(contact_mobile).strip(), cstr(contact_phone).strip())
	if party_type == "Customer":  # a Lead is converted before approval, its address is asked for then
		more_stops, more_notes = _address_problems(party_type, party, customer_address, shipping_address_name, contact_person)
		before = {
			"Quotation": _("the quotation goes for approval"),
			"Sales Order": _("confirming the order"),
		}.get(doctype)
		if before:
			from alantech_erp.sales.customer import tax_problem

			problem = tax_problem(party, customer_address, before)
			if problem:
				more_stops.append(problem[0])
				more_notes = [n for n in more_notes if customer_address]  # says the same as the address problem
		stops, notes = more_stops + stops, more_notes + notes
	if not stops and not notes:
		return {}
	title = {
		"Quotation": _("Correct before this quotation goes for approval:"),
		"Sales Order": _("Correct before this order is confirmed:"),
	}.get(doctype, _("Correct before saving:"))
	return {"title": title, "stops": stops, "notes": notes}
