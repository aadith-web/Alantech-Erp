# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""New wording of the document expiry alerts in saved Notification Email Templates.

ClickUp: https://app.clickup.com/t/14yr2e59582
Employee: "Your Passport expires in 14 days - Please update"; HR: "Passport of Vinitha K V expires
in 14 days - Please update". ensure_templates never changes a saved template, so a template still
holding the old default wording is moved to the new default here. A template HR has edited is kept.
"""

import frappe

from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import NOTIFICATIONS

OLD = {
	"document_expiry_hr": (
		"{{ document_type }} for {{ reference }} {{ expiry_text }}",
		"{{ document_type }} ({{ number }}) for {{ reference }} expires on {{ expiry_on }}.",
	),
	"document_expiry_employee": ("Your {{ document_type }} {{ expiry_text }}", None),
}


def execute():
	if not frappe.db.table_exists("Notification Email Template"):
		return
	for key, (old_subject, old_message) in OLD.items():
		row = frappe.db.get_value("Notification Email Template", key, ["subject", "message"], as_dict=True)
		if not row:
			continue  # ensure_templates creates it with the new wording
		updates = {}
		if (row.subject or "").strip() == old_subject:
			updates["subject"] = NOTIFICATIONS[key]["subject"]
		if old_message and (row.message or "").strip() == old_message:
			updates["message"] = NOTIFICATIONS[key]["message"]
		if updates:
			frappe.db.set_value("Notification Email Template", key, updates, update_modified=False)
