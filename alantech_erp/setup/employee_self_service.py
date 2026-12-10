"""Employee Self Service portal (sidebar + landing workspace).

The sidebar (employee_self_service/sidebar), the workspace and the my-profile page ship as files.
Number Cards are not synced from files, so the workspace's "my" cards are created here. Each card
counts only the signed-in user's records through a dynamic filter on `frappe.boot.alantech_employee`
(employee_self_service/boot.py); a user without an Employee sees 0.

Create-only: a card someone changed in the UI is left alone. Hooked in after_migrate.
"""

import json

import frappe

MODULE = "Employee Self Service"
ME = "frappe.boot.alantech_employee || ''"
NEXT_10_DAYS = "[frappe.datetime.get_today(), frappe.datetime.add_days(frappe.datetime.get_today(), 10)]"

# label: (doctype, static filters, dynamic filters [field, operator, js expression])
CARDS = {
	"My Attendance (This Month)": (
		"Attendance",
		[["status", "in", ["Present", "Work From Home", "Half Day"]], ["docstatus", "=", 1], ["attendance_date", "Timespan", "this month"]],
		[["employee", "=", ME]],
	),
	"My Absent Days (This Month)": (
		"Attendance",
		[["status", "=", "Absent"], ["docstatus", "=", 1], ["attendance_date", "Timespan", "this month"]],
		[["employee", "=", ME]],
	),
	"My Pending Leave Requests": (
		"Leave Application",
		[["status", "=", "Open"], ["docstatus", "=", 0]],
		[["employee", "=", ME]],
	),
	"My Documents Expiring (Next 10 Days)": (
		"Document",
		[],
		[["employee", "=", ME], ["expiry_date", "between", NEXT_10_DAYS]],
	),
	"My Pending Expense Claims": (
		"Expense Claim",
		[["docstatus", "=", 0]],
		[["employee", "=", ME]],
	),
}


def _rows(doctype, filters):
	return json.dumps([[doctype, *f] for f in filters])


def ensure_cards():
	for label, (doctype, filters, dynamic) in CARDS.items():
		if frappe.db.exists("Number Card", label) or not frappe.db.exists("DocType", doctype):
			continue
		frappe.get_doc(
			{
				"doctype": "Number Card",
				"name": label,
				"label": label,
				"type": "Document Type",
				"document_type": doctype,
				"function": "Count",
				"filters_json": _rows(doctype, filters),
				"dynamic_filters_json": _rows(doctype, dynamic),
				"is_public": 1,
				"is_standard": 0,
				"module": MODULE,
			}
		).insert(ignore_permissions=True)


def execute():
	ensure_cards()
