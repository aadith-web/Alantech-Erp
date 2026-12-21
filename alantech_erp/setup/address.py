"""Address: hide the County field on every address form (Frappe core field Address.county).

A Property Setter (hidden = 1), so it is applied on every `bench migrate` and survives updates to Frappe.
The stored value is left alone; the field just stops showing.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def hide_county():
	if not frappe.db.exists("DocType", "Address"):
		return
	make_property_setter("Address", "county", "hidden", 1, "Check", validate_fields_for_doctype=False)
