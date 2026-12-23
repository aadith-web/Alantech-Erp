# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer Type: Company or Individual only. ERPNext's third type, Partnership, is not offered.

Every rule here already treated a Partnership as a Company (sales/customer.py), so customers saved as
Partnership become Company: with the option gone they could not be saved any more. The same for a
value that still comes in, e.g. from an import, or India Compliance reading it from the GSTIN.
Suppliers keep the option. Runs after every migrate.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

COMPANY = "Company"
REMOVED = "Partnership"
OPTIONS = f"{COMPANY}\nIndividual"


def execute():
	if not frappe.db.exists("DocType", "Customer"):
		return  # ERPNext not installed on this site
	make_property_setter("Customer", "customer_type", "options", OPTIONS, "Text", validate_fields_for_doctype=False)
	frappe.db.set_value("Customer", {"customer_type": REMOVED}, "customer_type", COMPANY, update_modified=False)
	frappe.clear_cache(doctype="Customer")


def before_validate(doc, method=None):
	if doc.customer_type == REMOVED:
		doc.customer_type = COMPANY
