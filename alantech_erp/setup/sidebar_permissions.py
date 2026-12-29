"""Sidebar items and modules by designation: HR & Payroll and Sales & CRM (ClickUp 14yr2e5942j).

Source: sidebar_designation_permissions.json, generated from
Alantech_Sidebar_Designation_Permissions.xlsx (sheet "Sidebar Permission Matrix") by
apps/alantech_erp/scripts/sidebar_permissions_from_xlsx.py. In the workbook, module
"HRMS & Payroll" is the "HR & Payroll" sidebar and module "CRM" is the "Sales & CRM" sidebar.
Any non-empty cell gives the designation the item; a blank cell is no access.

Frappe shows a sidebar item to anyone who can open what it links to. A designation user also holds
Employee (self-service) and process roles (HR User, Sales User, Leave Approver ...), and those make
far more items visible than the workbook gives the designation. Taking the rights away would break
self-service and the workflows, so the desk is trimmed instead, per user, in the boot payload
(extend_bootinfo, which runs on every boot, cached or not) and on the /desk home page
(alantech_home_links):

* Who: a user whose active Employee has a designation listed in the workbook. Administrator, users
  holding System Manager (EXEMPT_ROLES) and users without such an Employee are not filtered.
* Items: a workbook row is shown only to the designations it names. A section's own "Dashboard"
  (not in the workbook) stays while its section still shows a link; other items the workbook
  does not list are left to permissions. A section left with no link is dropped.
  SELF_SERVICE_ITEMS are shown to every designation, whatever the workbook says: the employee opens
  them for their own records only (the DocType's permission hooks limit the rows).
* Modules: a designation with no item at all in a workbook module has no access to it. Its
  sidebars (MODULES: Sales & CRM and ERPNext's CRM for "CRM"; HR & Payroll for "HRMS & Payroll"),
  its workspaces (so the awesomebar no longer offers "Open CRM Workspace"), its app-rail entries
  and its /desk home card are removed.
* A workspace row the designation does not have (e.g. HR & Payroll "Desk" for shop-floor
  designations) is removed from the workspaces; a home card opening it opens the first item of
  the trimmed sidebar instead.

Only hides: Frappe's own permission filter has already run, so nothing is shown that the user
could not open. Rights on the DocTypes come from designation_roles.py. Self-service stays on the
Employee Self Service sidebar.
"""

import json
import os
from dataclasses import dataclass, field

import frappe

SPEC_FILE = os.path.join(os.path.dirname(__file__), "sidebar_designation_permissions.json")

EXEMPT_ROLES = {"System Manager"}
# workbook sidebar -> the Frappe modules whose sidebars and workspaces it stands for
MODULES = {
	"HR & Payroll": {"HR and Payroll"},
	"Sales & CRM": {"Sales and CRM", "CRM"},
}
# (link_type, link_to) every employee keeps, because the DocType's permission hooks show them only
# their own records. Kept here and not in the workbook JSON, which is regenerated from the .xlsx.
SELF_SERVICE_ITEMS = {
	"HR & Payroll": {("DocType", "Employee Asset Handover")},
}
SECTION_DASHBOARD_LABEL = "Dashboard"
NOT_LINKS = ("Section Break", "Spacer")


def load_spec():
	cache = getattr(frappe.local, "alt_sidebar_spec", None)
	if cache is None:
		with open(SPEC_FILE) as f:
			cache = json.load(f)
		frappe.local.alt_sidebar_spec = cache
	return cache


def item_rules(sidebar):
	"""{(link_type, link_to): row} for one sidebar of the workbook."""
	return {(r["link_type"], r["link_to"]): r for r in load_spec()["sidebars"].get(sidebar, [])}


def user_designation(user):
	"""The designation of the user's active Employee, if the workbook lists it."""
	if user in ("Administrator", "Guest"):
		return None
	designation = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "designation")
	return designation if designation in load_spec()["designations"] else None


def filtered_designation(user=None, roles=None):
	"""The designation whose workbook column applies to `user`, or None when nothing is filtered."""
	user = user or frappe.session.user
	roles = roles if roles is not None else frappe.get_roles(user)
	if EXEMPT_ROLES & set(roles):
		return None
	return user_designation(user)


def has_module_access(sidebar, designation):
	return any(designation in row["designations"] for row in load_spec()["sidebars"].get(sidebar, []))


@dataclass
class Scope:
	"""What one designation loses outside the sidebar items."""

	designation: str
	modules: set = field(default_factory=set)  # Frappe modules with no access
	workspaces: set = field(default_factory=set)  # workspace rows not given to the designation


def scope_for(designation):
	scope = Scope(designation)
	for sidebar, modules in MODULES.items():
		if not has_module_access(sidebar, designation):
			scope.modules |= modules
		for row in load_spec()["sidebars"].get(sidebar, []):
			if row["link_type"] == "Workspace" and designation not in row["designations"]:
				scope.workspaces.add(row["link_to"])
	return scope


# ---------------------------------------------------------------- sidebar items
def _is_link(item):
	return item.get("type") not in NOT_LINKS


def _decide(item, rules, designation, self_service=()):
	"""True (keep), False (hide) or None (section dashboard: decided by its section)."""
	key = (item.get("link_type"), item.get("link_to"))
	if key in self_service:
		return True
	row = rules.get(key)
	if row:
		return designation in row["designations"]
	if item.get("link_type") == "Dashboard" and item.get("label") == SECTION_DASHBOARD_LABEL:
		return None
	return True  # added to the sidebar after the workbook: permissions decide


def filter_items(items, sidebar, designation):
	"""The items of `sidebar` the designation keeps (see the module docstring)."""
	rules = item_rules(sidebar)
	self_service = SELF_SERVICE_ITEMS.get(sidebar, ())

	# group the flat list into [section break or None, [items]]
	sections, current = [], [None, []]
	for item in items:
		if item.get("type") == "Section Break":
			sections.append(current)
			current = [item, []]
		else:
			current[1].append(item)
	sections.append(current)

	out = []
	for head, members in sections:
		decided = [(item, _decide(item, rules, designation, self_service) if _is_link(item) else True) for item in members]
		has_link = any(keep and _is_link(item) for item, keep in decided)
		kept = [item for item, keep in decided if keep or (keep is None and has_link)]
		if head is None:
			out.extend(kept)
		elif has_link:
			out.extend([head, *kept])
	return out


# ---------------------------------------------------------------- boot payload
def apply(bootinfo, user=None):
	"""Trim the boot payload for the user's designation. Returns the shells changed or removed."""
	user = user or frappe.session.user
	designation = filtered_designation(user)
	if not designation:
		return []
	scope = scope_for(designation)
	sidebars = bootinfo.get("module_sidebars") or {}

	changed, removed = [], set()
	for name, entry in list(sidebars.items()):
		if entry.get("module") in scope.modules:
			removed.add(name)
			continue
		if name not in load_spec()["sidebars"]:
			continue
		items = filter_items(entry.get("items") or [], name, designation)
		if len(items) == len(entry.get("items") or []):
			continue
		if any(_is_link(i) for i in items):
			entry["items"] = items
			changed.append(name)
		else:
			removed.add(name)  # nothing left to open: the desk drops the shell, as Frappe does

	for name in removed:
		sidebars.pop(name, None)
	_remove_workspaces(bootinfo, scope)
	_remove_dock_entries(bootinfo, removed)
	if changed or removed:
		_rebuild_routing(bootinfo)
	return changed + sorted(removed)


def _remove_workspaces(bootinfo, scope):
	"""Workspaces of modules without access, and workspace rows not given (desk search, routes)."""
	workspaces = bootinfo.get("workspaces")
	if not isinstance(workspaces, dict) or not workspaces.get("pages"):
		return
	pages = [
		p for p in workspaces["pages"]
		if p.get("module") not in scope.modules and p.get("name") not in scope.workspaces
	]
	if len(pages) != len(workspaces["pages"]):
		bootinfo.workspaces = {**workspaces, "pages": pages}  # a copy: the source may be cached


def _remove_dock_entries(bootinfo, shells):
	if not shells:
		return

	def keep(entry):
		return not (entry.get("link_type") == "Sidebar" and entry.get("link_to") in shells)

	if isinstance(bootinfo.get("dock"), dict):
		bootinfo.dock = {app: [e for e in rows or [] if keep(e)] for app, rows in bootinfo.dock.items()}
	for app in bootinfo.get("app_data") or []:
		if app.get("dock"):
			app["dock"] = [e for e in app["dock"] if keep(e)]


def _rebuild_routing(bootinfo):
	"""Entity -> shell maps are built from the sidebars, so rebuild them from the trimmed ones."""
	from frappe.boot import build_entity_module_map
	from frappe.desk.desk_views import DeskViews
	from frappe.desk.doctype.sidebar.sidebar import build_canonical_shells

	bootinfo.entity_module = build_entity_module_map(bootinfo.module_sidebars)
	if "canonical_shell" in bootinfo:
		default_workspace = ((bootinfo.get("user") or {}).get("default_workspace") or {}).get("name")
		bootinfo.canonical_shell, bootinfo.home_shell = build_canonical_shells(
			bootinfo.module_sidebars, bootinfo.entity_module, DeskViews(), default_workspace=default_workspace
		)


def extend_bootinfo(bootinfo):
	apply(bootinfo)


# ---------------------------------------------------------------- /desk home page
def _hidden_targets(scope):
	"""URL first segments and lower-cased workspace names a hidden module is reached by."""
	from frappe.desk.doctype.sidebar.sidebar import shell_slug

	shells = set()
	for module in scope.modules:
		shells.add(module)
		shells.update(frappe.get_all("Sidebar", filters={"module": module}, pluck="name"))
	workspaces = set(frappe.get_all("Workspace", filters={"module": ["in", list(scope.modules)]}, pluck="name")) if scope.modules else set()
	segments = {shell_slug(s) for s in shells} | {frappe.utils.slug(w) for w in workspaces}
	return segments, {w.lower() for w in workspaces}


def _url_segment(target):
	parts = str(target or "").split("?")[0].strip("/").split("/")
	return parts[1].lower() if len(parts) > 1 and parts[0] == "desk" else None


def _landing(sidebar, designation):
	"""Where the trimmed `sidebar` opens for this user (its first link), or None."""
	from frappe.desk.doctype.sidebar.sidebar import get_module_landing_route, resolve_sidebar

	resolved = resolve_sidebar(sidebar, frappe.session.user)
	if not resolved:
		return None
	items = filter_items(resolved.items, sidebar, designation)
	return get_module_landing_route(items)


def home_links(section, links):
	"""alantech_home_links hook: drop module cards the designation has no access to."""
	if section != "modules":
		return links
	designation = filtered_designation()
	if not designation:
		return links
	scope = scope_for(designation)
	segments, workspaces = _hidden_targets(scope)
	own_workspace = {
		row["link_to"].lower(): sidebar
		for sidebar, rows in load_spec()["sidebars"].items()
		for row in rows if row["link_type"] == "Workspace"
	}

	out = []
	for link in links:
		target, kind = str(link.get("target") or ""), link.get("link_type")
		if kind == "Workspace" and target.lower() in workspaces:
			continue
		if kind == "URL" and _url_segment(target) in segments:
			continue
		if kind == "Workspace" and target in scope.workspaces:
			# the module stays but its home workspace is not given: open its first item instead
			route = _landing(own_workspace.get(target.lower()), designation)
			if not route:
				continue
			link = {**link, "link_type": "URL", "target": route}
		out.append(link)
	return out
