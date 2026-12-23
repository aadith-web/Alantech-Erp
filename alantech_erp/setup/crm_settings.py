"""CRM Settings: the "Frappe CRM" section (data synchronization with the Frappe CRM site) is not used.

Property Setters that hide the section and its fields, applied on every `bench migrate` (after_migrate in hooks.py).
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

HIDDEN_FIELDS = (
	"frappe_crm_section",
	"column_break_jbzj",
	"enable_frappe_crm_data_synchronization",
	"allowed_users",
)


def hide_frappe_crm_section():
	if not frappe.db.exists("DocType", "CRM Settings"):
		return
	for fieldname in HIDDEN_FIELDS:
		make_property_setter("CRM Settings", fieldname, "hidden", 1, "Check", validate_fields_for_doctype=False)
