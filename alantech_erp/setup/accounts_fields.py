"""Fields the MSME reminder and Petty Cash need. Run on install and after every migrate: the patches that first added
them run once, and never on a new site."""

import frappe

from alantech_erp.patches.v16 import add_msme_notification_days, add_petty_cash_issue_entry_type


def execute():
	# only when missing: 0 days (reminder off) is the user's own choice
	if not frappe.db.exists("Custom Field", {"dt": "Accounts Settings", "fieldname": "alt_msme_notification_days"}):
		add_msme_notification_days.execute()
	add_petty_cash_issue_entry_type.execute()
