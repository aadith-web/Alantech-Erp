"""/desk home: a business module card shows only when the user can open that module's sidebar.

The Business Modules cards (Alantech Home Settings > Modules) each open something that belongs to
a sidebar: a workspace, a URL into a sidebar, or a list of a doctype. A user who cannot see
anything in that sidebar (no role on its DocTypes, workspaces or pages) must not get the card.
A sidebar counts as open for the user when it still has a DocType, Report or Page row they have the
role for (Frappe's own permission filter, via resolve_sidebar). Workspace-only sidebars do not count.

Which sidebar a card belongs to:
  URL                      the sidebar whose route segment is in the URL (/desk/sales-and-crm/...)
  Workspace                the sidebar that lists that workspace
  List / Form / New        the sidebar that owns the doctype (is_default_module first)

A card whose sidebar cannot be found is left as it is. Cards are not changed for System Manager,
who sees every sidebar.

Hook (hooks.py): alantech_home_links = ["alantech_erp.setup.home_module_cards.home_links"]
"""

import frappe

from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar, shell_slug

EXEMPT_ROLES = {"System Manager"}


def _sidebar_for_url(target):
	parts = str(target or "").split("?")[0].strip("/").split("/")
	if len(parts) < 2 or parts[0] != "desk":
		return None
	segment = parts[1].lower()
	for name in frappe.get_all("Sidebar", pluck="name"):
		if shell_slug(name).lower() == segment:
			return name
	return None


def _sidebar_for_item(link_type, link_to):
	"""Sidebar that lists `link_to` as a `link_type` row; a default-module claim wins."""
	rows = frappe.db.sql(
		"""select parent from `tabSidebar Item`
		where link_type = %s and link_to = %s order by is_default_module desc, idx""",
		(link_type, link_to),
	)
	return rows[0][0] if rows else None


def _sidebar_for_link(link):
	kind, target = link.get("link_type"), link.get("target")
	if kind == "URL":
		return _sidebar_for_url(target)
	if kind == "Workspace":
		name = _sidebar_for_item("Workspace", target)
		if name:
			return name
		module = frappe.db.get_value("Workspace", target, "module")
		return module if module and frappe.db.exists("Sidebar", module) else None
	if kind in ("List", "Form", "New") and target:
		return _sidebar_for_item("DocType", target)
	return None


def _can_read_item(item):
	"""A DocType, Report or Page row the user has the role for. Workspaces are not counted: many
	are public, so a workspace row alone says nothing about what the user may do in the module."""
	kind, target = item.get("link_type"), item.get("link_to")
	if item.get("type") != "Link" or not target:
		return False
	if kind == "DocType":
		return bool(frappe.has_permission(target, "read"))
	if kind in ("Report", "Page"):
		try:
			return bool(frappe.get_cached_doc(kind, target).is_permitted())
		except Exception:
			return False
	return False


def _can_open_sidebar(sidebar, user):
	"""True when the user has at least one permitted DocType / Report / Page row in the sidebar."""
	resolved = resolve_sidebar(sidebar, user)
	return bool(resolved) and any(_can_read_item(item) for item in resolved.items)


def home_links(section, links):
	"""Drop a module card whose sidebar this user cannot open at all."""
	if section != "modules":
		return links
	if EXEMPT_ROLES.intersection(frappe.get_roles()):
		return links
	user = frappe.session.user
	out = []
	for link in links:
		sidebar = _sidebar_for_link(link)
		if sidebar is None or _can_open_sidebar(sidebar, user):
			out.append(link)
	return out
