# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once, for a site that already has the Zoho layout of the Quotation: Customer and Contact Name move from Quote
Information to the section with the addresses. A new site gets it from setup/zoho_quotation.py."""

import json

import frappe

from alantech_erp.setup.zoho_quotation import DEPENDS, _set

WITH_ADDRESS = ("quotation_to", "party_name", "customer_name")


def execute():
	setter = {"doc_type": "Quotation", "doctype_or_field": "DocType", "property": "field_order"}
	order = json.loads(frappe.db.get_value("Property Setter", setter, "value") or "[]")
	if not {"alt_subject", "billing_address_section", "col_break98", "contact_person", *WITH_ADDRESS} <= set(order):
		return
	order = [f for f in order if f not in (*WITH_ADDRESS, "contact_person")]
	at = order.index("billing_address_section") + 1
	order[at:at] = WITH_ADDRESS
	order.insert(order.index("col_break98") + 1, "contact_person")
	_set("Quotation", None, "field_order", json.dumps(order), "Data")
	_set("Quotation", "billing_address_section", "label", "Address and Contact", "Data")
	_set("Quotation", "customer_name", "depends_on", DEPENDS["customer_name"], "Data")
	frappe.db.delete("Property Setter", {"doc_type": "Quotation", "field_name": "party_name", "property": "label", "value": "Account Name"})
	frappe.clear_cache(doctype="Quotation")
