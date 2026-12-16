"""Customer form: hide the "Loyalty Points" section (loyalty_points_tab) and the Loyalty Program
fields under it. Applied as a Property Setter, so it is a Customize Form change that can be
reverted from the UI. Skipped when the setter already exists."""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
	name = "Customer-loyalty_points_tab-hidden"
	if frappe.db.exists("Property Setter", name):
		return
	make_property_setter(
		"Customer",
		"loyalty_points_tab",
		"hidden",
		"1",
		"Check",
	)
