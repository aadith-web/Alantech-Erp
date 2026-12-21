"""Once: remove the Lead "Qualification Notes" custom field.

Fixtures add and update custom fields but do not delete them, so a field removed from
fixtures/custom_field.json stays on sites until this patch deletes it. The Notes tab
(Lead.notes) holds the note that Not Qualified needs.
"""

import frappe

FIELD = "Lead-alt_qualification_notes"


def execute():
	if not frappe.db.exists("Custom Field", FIELD):
		return
	frappe.delete_doc("Custom Field", FIELD, force=1, ignore_permissions=True)
	frappe.clear_cache(doctype="Lead")
