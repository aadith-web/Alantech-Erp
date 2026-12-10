# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""/desk home: the HR & Payroll card opens the HR Manager Dashboard for HR Managers and HR Users.

The card (Alantech Home Settings > Modules, alantech_branding) opens the HR & Payroll workspace.
For a user with the HR Manager or HR User role it opens the "Human Resource" dashboard in the
HR & Payroll sidebar instead (/desk/hr-and-payroll/dashboard-view/Human Resource). Everyone else
keeps the workspace. The admin's row is not changed: only what this user's home page gets.

Hook (hooks.py): alantech_home_links = ["alantech_erp.hr_and_payroll.home.home_links"]
"""

import frappe

HR_ROLES = {"HR Manager", "HR User"}
WORKSPACE = "HR & Payroll"
DASHBOARD_ROUTE = "/desk/hr-and-payroll/dashboard-view/Human Resource"


def home_links(section, links):
	if section != "modules" or not HR_ROLES.intersection(frappe.get_roles()):
		return links
	for link in links:
		if link.get("link_type") == "Workspace" and link.get("target") == WORKSPACE:
			link.update(link_type="URL", target=DASHBOARD_ROUTE)
	return links
