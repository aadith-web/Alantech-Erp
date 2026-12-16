"""India Payroll on the Frappe HR rail.

India Payroll (frappe/india-payroll, installed 2026-11-19) is a companion app: no apps-screen tile
of its own, its module is meant to sit on the host app's rail (Frappe HR). Its version 16.2 still
ships the old `desktop_icon/` and `workspace_sidebar/` files, which this Frappe no longer imports,
and no `Dock` record that would mount it on Frappe HR, so it showed nowhere on the desk.

`execute` adds an "India Payroll" entry (module India Payroll, its sidebar computed from the
module's contents) to the site's arrangement of the Frappe HR rail. Same rule as
employee_grade.add_sub_band_to_sidebar: with no site arrangement yet, one is written that keeps
the HRMS rail and appends India Payroll; an existing arrangement only gets the entry appended; one
that already names India Payroll (also hidden by HR in Manage Dock) is left as it is.

Once India Payroll ships its own `Dock` mount, Frappe mounts it on the Frappe HR rail itself and
this entry merges with it (a dock entry is identified by its destination).

EPF defaults (ClickUp 14yr2e596by): India Payroll's two Employee Provident Fund toggles on the
Salary Structure Assignment (India Payroll tab), "EPF Applicable" and "Contribute on Actual PF
Wage", start ticked on a new assignment (form, Create Salary Structure popup, API, import) instead
of HR ticking them each time. Property Setters (default 1), India Payroll's fields stay its own.
Existing assignments are left as they are; HR can still untick either.

hooks.py: after_migrate.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

HOST_APP = "hrms"
APP = "india_payroll"
MODULE = "India Payroll"
ENTRY = {"link_type": "Sidebar", "link_to": MODULE, "icon": "badge-indian-rupee", "title": "India Payroll"}


ASSIGNMENT = "Salary Structure Assignment"
EPF_DEFAULT_ON = ("epf_applicable", "contribute_on_actual_pf_wage")


def execute():
	add_india_payroll_to_hr_rail()
	set_epf_defaults()


def set_epf_defaults():
	"""New Salary Structure Assignments: both EPF toggles ticked (ClickUp 14yr2e596by)."""
	meta = frappe.get_meta(ASSIGNMENT)
	for fieldname in EPF_DEFAULT_ON:
		if meta.has_field(fieldname):
			make_property_setter(
				ASSIGNMENT, fieldname, "default", "1", "Text", validate_fields_for_doctype=False
			)


def add_india_payroll_to_hr_rail():
	installed = frappe.get_installed_apps()
	if APP not in installed or HOST_APP not in installed or not frappe.db.exists("Module Def", MODULE):
		return
	from frappe.desk.doctype.dock.dock import get_site_dock, resolve_app_dock, save_site_dock

	site_rows = get_site_dock(HOST_APP)
	if any(row.get("link_type") == ENTRY["link_type"] and row.get("link_to") == MODULE for row in site_rows):
		return  # already arranged by the site (or hidden on purpose): leave it
	if site_rows:
		rows = [dict(row) for row in site_rows]
	else:
		# no site arrangement: start from the HRMS rail as it ships
		rows = [
			{"link_type": e.get("link_type"), "link_to": e.get("link_to"), "url": e.get("url")}
			for e in resolve_app_dock(HOST_APP, upto="app", gated=False)
		]
	save_site_dock(HOST_APP, rows + [dict(ENTRY)])
