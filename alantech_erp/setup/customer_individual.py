"""Customer of type Individual: First Name (required) and Last Name (optional); Customer Name is the two joined.

The fields are created on every `bench migrate` (after_migrate in hooks.py). The name is joined on the form
(public/js/customer.js) and again on save (sales/customer.py fill_individual_name).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

INDIVIDUAL_ONLY = 'eval:doc.customer_type == "Individual"'

CUSTOM_FIELDS = {
	"Customer": [
		{
			"fieldname": "alt_first_name",
			"label": "First Name",
			"fieldtype": "Data",
			"insert_after": "customer_type",
			"depends_on": INDIVIDUAL_ONLY,
			"mandatory_depends_on": INDIVIDUAL_ONLY,
		},
		{
			"fieldname": "alt_last_name",
			"label": "Last Name",
			"fieldtype": "Data",
			"insert_after": "alt_first_name",
			"depends_on": INDIVIDUAL_ONLY,
			"mandatory_depends_on": "",  # optional; written, so it is also taken off a site that has it
		},
	],
}


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	# Middle Name is not used on a Contact (the Contact made for a customer)
	if frappe.db.exists("DocType", "Contact"):
		make_property_setter("Contact", "middle_name", "hidden", 1, "Check", validate_fields_for_doctype=False)


def join_name(first_name, last_name):
	return " ".join(p.strip() for p in (first_name, last_name) if p and p.strip())
