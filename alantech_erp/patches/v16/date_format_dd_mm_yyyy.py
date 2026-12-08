"""Site date format d/m/Y: System Settings > Date Format = dd/mm/yyyy.

Every date Frappe shows (lists, forms, reports, prints, messages) follows this setting; the
alantech dashboards, home page and offer letter use it too. Date field hints (alantech_branding
placeholders) follow it on the next migrate.
"""

import frappe


def execute():
	if frappe.db.get_single_value("System Settings", "date_format") == "dd/mm/yyyy":
		return
	settings = frappe.get_single("System Settings")
	settings.date_format = "dd/mm/yyyy"
	settings.flags.ignore_mandatory = True
	settings.save(ignore_permissions=True)
