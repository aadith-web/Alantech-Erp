"""Dashboards in sidebars: the Dashboard form picks the sidebar, and the sidebar's Items show it.

A Dashboard form has a Link field "Show in Sidebar" (alt_sidebar). Saving the Dashboard:
- adds a Dashboard row (Link To = this Dashboard) at the top of the chosen sidebar's Items, unless
  the sidebar already has a row for it;
- removes that row from the sidebar it was in before, if the field changed.

The Sales & CRM sidebar is the exception: it shows one dashboard at a time. Choosing it on a
Dashboard makes that Dashboard the only one in Sales & CRM (the others lose the field and their rows).

The CRM dashboard page has a dropdown (sidebar_dashboard_options / set_sidebar_dashboard) that does
the same as the Sales & CRM choice on the Dashboard form, and sidebar_payload hands the desk the
sidebars after a change, so the sidebar redraws without a reload.
"""

import frappe

from alantech_erp.setup import sidebar_permissions as sp

SIDEBAR = "Sales & CRM"
FIELD = "alt_sidebar"
DASHBOARD_ICON = "layout-dashboard"

# keys of a Sidebar Item row that are not data
ROW_META = {"name", "parent", "parenttype", "parentfield", "idx", "doctype", "docstatus", "modified", "modified_by", "creation", "owner"}


def selected_dashboard():
	"""The Dashboard the Sales & CRM sidebar shows (its Dashboard row's Link To), or None."""
	rows = frappe.get_all(
		"Sidebar Item",
		filters={"parent": SIDEBAR, "parenttype": "Sidebar", "type": "Link", "link_type": "Dashboard"},
		pluck="link_to",
		order_by="idx asc",
		limit=1,
	)
	return rows[0] if rows else None


# ---------------------------------------------------------------- sidebar items
def _row_key(item):
	return (item.get("type"), item.get("link_type"), item.get("link_to"), item.get("label"))


def _is_dashboard_link(item, name=None):
	return item.get("type") == "Link" and item.get("link_type") == "Dashboard" and (name is None or item.get("link_to") == name)


def _dashboard_item(name):
	return {
		"added": 0,
		"child": 0,
		"collapsible": 1,
		"hidden": 0,
		"icon": DASHBOARD_ICON,
		"indent": 0,
		"is_default_module": 0,
		"item_type": "Dashboard",
		"keep_closed": 0,
		"label": "Dashboard",
		"link_doctype": "Dashboard",
		"link_to": name,
		"link_type": "Dashboard",
		"open_in_new_tab": 0,
		"show_arrow": 0,
		"type": "Link",
	}


def _drop_empty_sections(items):
	"""Sections (a Section Break and the links after it) with no link left are dropped."""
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
		if head is None:
			out.extend(members)
		elif any(m.get("type") not in sp.NOT_LINKS for m in members):
			out.extend([head, *members])
	return out


def single_dashboard_items(items, dashboard):
	"""The items with every Dashboard link replaced by one link to `dashboard` (None: no link)."""
	kept = _drop_empty_sections([i for i in items if not _is_dashboard_link(i)])
	return [_dashboard_item(dashboard), *kept] if dashboard else kept


def _save_items(sidebar, items):
	# other rows of the sidebar may link to doctypes this site lacks (HR & Payroll's Loan rows):
	# those are not ours to block a Dashboard change on
	sidebar.flags.ignore_links = True
	sidebar.items = []
	for item in items:
		sidebar.append("items", {k: v for k, v in item.items() if k not in ROW_META})
	sidebar.save(ignore_permissions=True)


def sync_sidebar(dashboard):
	"""Make the Sales & CRM Sidebar show one Dashboard row, to `dashboard` (None: none).

	Returns True when the record was saved.
	"""
	if not frappe.db.exists("Sidebar", SIDEBAR):
		return False
	sidebar = frappe.get_doc("Sidebar", SIDEBAR)
	current = [row.as_dict() for row in sidebar.items]
	new = single_dashboard_items(current, dashboard)
	if [_row_key(i) for i in new] == [_row_key(i) for i in current]:
		return False
	_save_items(sidebar, new)
	return True


def add_dashboard_row(sidebar_name, dashboard):
	"""Put a Dashboard row for `dashboard` at the top of `sidebar_name`, unless it has one."""
	sidebar = frappe.get_doc("Sidebar", sidebar_name)
	current = [row.as_dict() for row in sidebar.items]
	if any(_is_dashboard_link(i, dashboard) for i in current):
		return False
	_save_items(sidebar, [_dashboard_item(dashboard), *current])
	return True


def remove_dashboard_row(sidebar_name, dashboard):
	"""Take the Dashboard row for `dashboard` out of `sidebar_name` (sections left empty go too)."""
	sidebar = frappe.get_doc("Sidebar", sidebar_name)
	current = [row.as_dict() for row in sidebar.items]
	kept = [i for i in current if not _is_dashboard_link(i, dashboard)]
	if len(kept) == len(current):
		return False
	_save_items(sidebar, _drop_empty_sections(kept))
	return True


# ---------------------------------------------------------------- Dashboard form
def on_update(doc, method=None):
	"""Dashboard on_update: move its sidebar row when the "Show in Sidebar" field changed."""
	before = doc.get_doc_before_save()
	prev = before.get(FIELD) if before else None
	cur = doc.get(FIELD)
	if prev == cur:
		return

	if prev and frappe.db.exists("Sidebar", prev):
		remove_dashboard_row(prev, doc.name)
	if cur == SIDEBAR:
		# one dashboard in Sales & CRM: the others lose the field, then the row is set
		frappe.db.sql(
			"update `tabDashboard` set `{field}` = NULL where name != %(name)s and `{field}` = %(sidebar)s".format(field=FIELD),
			{"name": doc.name, "sidebar": SIDEBAR},
		)
		sync_sidebar(doc.name)
	elif cur and frappe.db.exists("Sidebar", cur):
		add_dashboard_row(cur, doc.name)


# ---------------------------------------------------------------- dashboard page dropdown
@frappe.whitelist()
def sidebar_dashboard_options():
	"""The CRM-related Dashboards the user can read (their module is a Sales & CRM module, or Selling),
	and the one the Sales & CRM sidebar shows."""
	modules = sorted(sp.MODULES[SIDEBAR] | {"Selling"})
	names = set(frappe.get_list("Dashboard", filters={"module": ["in", modules]}, pluck="name"))
	selected = selected_dashboard()
	if selected:
		names.add(selected)  # the one showing now, even if it is from another module
	return {"selected": selected, "options": sorted(names)}
