"""HR & Payroll: the sidebars, cards and workspaces are for HR and employees only.

A user with none of HR_ROLES does not get any HR sidebar (HR & Payroll, Employee Self Service and
the hrms sidebars: HR Setup, Leaves, Payroll, Shift & Attendance, Expenses, Performance, Recruitment,
Tenure, Tax & Benefits), the HR & Payroll home card, or the HR workspaces. System Manager sees all.

Hooks (hooks.py):
  extend_bootinfo        alantech_erp.setup.hr_access.extend_bootinfo   (trims the /desk sidebar)
  alantech_home_links    alantech_erp.setup.hr_access.home_links        (drops the HR home card)
"""

import frappe

from alantech_erp.setup import sidebar_permissions as sp
from alantech_erp.setup.home_module_cards import _sidebar_for_link

HR_ROLES = {"HR Manager", "HR User", "Employee"}
EXEMPT_ROLES = {"System Manager"}
# sidebars that are HR by name, besides every sidebar shipped by hrms
HR_SIDEBAR_NAMES = {"HR & Payroll", "Employee Self Service"}


def has_hr_access(user=None):
	roles = set(frappe.get_roles(user or frappe.session.user))
	return bool(roles & (HR_ROLES | EXEMPT_ROLES))


def _is_hr_sidebar(name, app=None):
	return name in HR_SIDEBAR_NAMES or app == "hrms"


def _hr_sidebars():
	"""Names of the HR sidebars on this site."""
	rows = frappe.get_all("Sidebar", fields=["name", "app"])
	return {r.name for r in rows if _is_hr_sidebar(r.name, r.app)}


# masters that HR & Payroll lists but that belong to Setup / Assets: their connection cards stay
SHARED_MASTERS = {"Company", "Branch", "Department", "Designation", "Holiday List", "Asset", "Asset Repair"}
HR_DOCTYPE_MODULES = {"HR", "Payroll", "AlanTech"}
HR_DOCTYPE_NAMES = {"Employee"}  # Setup module, but the HR record itself


def hr_doctypes(sidebars, hidden):
	"""Doctypes whose connection cards are HR: the HR sidebars' doctype rows that are HR modules,
	the HR modules' own doctypes, and Employee. A Timesheet or Activity Type stays visible."""
	listed = {
		item.get("link_to")
		for name in hidden
		for item in (sidebars.get(name, {}).get("items") or [])
		if item.get("type") == "Link" and item.get("link_type") == "DocType" and item.get("link_to")
	}
	by_module = frappe.get_all(
		"DocType",
		filters={"name": ["in", list(listed)], "module": ["in", list(HR_DOCTYPE_MODULES)]},
		pluck="name",
	)
	module_doctypes = frappe.get_all("DocType", filters={"module": ["in", ["HR", "Payroll"]]}, pluck="name")
	names = set(by_module) | set(module_doctypes) | (HR_DOCTYPE_NAMES & listed)
	return sorted(names - SHARED_MASTERS)


def extend_bootinfo(bootinfo):
	sidebars = bootinfo.get("module_sidebars") or {}
	if has_hr_access():
		bootinfo.alantech_hr_doctypes = []
		return
	hidden = {name for name, entry in sidebars.items() if _is_hr_sidebar(name, entry.get("app"))}
	# the form's connection cards for these doctypes are hidden by setup's connections_sidebar.js
	bootinfo.alantech_hr_doctypes = hr_doctypes(sidebars, hidden)
	if not hidden:
		return
	modules = {entry.get("module") for name, entry in sidebars.items() if name in hidden and entry.get("module")}
	for name in hidden:
		sidebars.pop(name, None)
	scope = sp.Scope(designation="", modules=modules)
	sp._remove_workspaces(bootinfo, scope)
	sp._remove_dock_entries(bootinfo, hidden)
	sp._rebuild_routing(bootinfo)


def home_links(section, links):
	if section != "modules" or has_hr_access():
		return links
	hr = _hr_sidebars()
	return [link for link in links if _sidebar_for_link(link) not in hr]
