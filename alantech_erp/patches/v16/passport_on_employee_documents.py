"""Passport: listed on every Employee's Documents section as optional (not mandatory at joining),
and its number checked with the Passport format (Indian Passport for Indian employees,
document_number.rules_for). Passport documents saved before keep their number."""

import frappe


def execute():
	frappe.reload_doc("alantech", "doctype", "document_type_master")
	if not frappe.db.exists("Document Type Master", "Passport"):
		return
	frappe.db.set_value(
		"Document Type Master",
		"Passport",
		{
			"mandatory_at_joining": 0,
			"show_on_employee_documents": 1,
			"number_required": 1,
			"number_format": "Passport",
			"number_example": "A1234567",
		},
		update_modified=False,
	)
