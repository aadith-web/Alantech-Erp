"""Customer: hide the Portal Users tab and the Supplier Numbers table on the Customer form.

A Property Setter on the tab break (and the table), so it is applied on every `bench migrate`.
Existing portal user rows are kept; they just stop showing.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def hide_portal_users():
	if not frappe.db.exists("DocType", "Customer"):
		return
	for fieldname in ("portal_users_tab", "portal_users", "supplier_numbers"):
		make_property_setter("Customer", fieldname, "hidden", 1, "Check", validate_fields_for_doctype=False)
