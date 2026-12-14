"""Address Postal Code (pincode) is optional, on the Address form and in the New Address dialog.

Frappe does not make pincode mandatory, but a Property Setter on a site can. This clears it on every
migrate so the field stays optional (the dialog side is in public/js/address_quick_entry.js).
"""

import frappe


def execute():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	if not frappe.get_meta("Address").has_field("pincode"):
		return
	make_property_setter("Address", "pincode", "reqd", 0, "Check", validate_fields_for_doctype=False)
	make_property_setter("Address", "pincode", "mandatory_depends_on", "", "Code", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Address")
