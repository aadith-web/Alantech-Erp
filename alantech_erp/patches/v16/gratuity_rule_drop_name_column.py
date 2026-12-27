"""Once: the Gratuity Rule column break beside the Name box (custom field alt_name_column) goes.

Disable now sits after Minimum Year for Gratuity (property setter Gratuity Rule-main-field_order),
so the column it opened next to the Name box is no longer needed. Fixtures never delete a record,
so it is removed here.
"""

import frappe


def execute():
	name = "Gratuity Rule-alt_name_column"
	if frappe.db.exists("Custom Field", name):
		frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
		frappe.clear_cache(doctype="Gratuity Rule")
