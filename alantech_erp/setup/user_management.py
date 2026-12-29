# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""User and role management for HR Manager, HR User and Managing Director (ClickUp 14yr2e5942j).

Frappe gives the Users sidebar (User, Role, User Group, User Invitation, Role Profile, Module
Profile, User Permission, Role Permission for Page and Report, Permission Inspector, Activity Log,
Access Log) to System Manager only. These roles manage users and roles too:

    execute()  after_migrate (hooks.py). Create-only Custom DocPerm rows (GRANTS): a rule someone
               already changed is kept. User rows include level 1 (the Roles / Role Profiles part
               of the form). No delete on User and Role: disable a user, a role is in use.
               None of these DocTypes is in the designation matrix, so designation_roles keeps them.

               Also the Users workspace (sidebar Home) and the User Doctype Permissions report.
    Kept for System Manager: the Role Permissions Manager page, User Type, API keys, and every
    Frappe action that calls frappe.only_for("System Manager").

Desk (extend_bootinfo, alantech_home_links): Frappe shares every user's own User record with them,
so "may read User" is true for everyone. A user without a role that reads User (is_user_manager)
gets no Users module sidebar and no home / Settings menu link to these DocTypes. The same for
HR & Payroll > Users & Roles (User Management, Role Management; hr_and_payroll/sidebar).

User list (user_query_conditions, permission_query_conditions in hooks.py): user managers see every
user, everyone else only their own record. Link fields to User still find every user.

User list Status (public/js/user_list.js): user managers get a switch, everyone else a read-only badge
(get_user_status, because "select" alone does not return the Enabled field). Employee Number is
User.alt_employee_number (setup/employee_fields.py keeps it equal to the linked employee's), read the
same way for "select" only (get_user_employee_numbers).

Guards (doc_events validate; a System Manager or Administrator is not checked):
    User          Enabled is changed only by a user manager: the share on their own record would
                  otherwise let any employee change it
    User          admin roles (ADMIN_ROLES) cannot be given or taken away, and another user who
                  holds one cannot be changed
    Role Profile  admin roles cannot be added to or removed from a profile
    Role          the admin roles themselves cannot be changed
"""

import frappe
from frappe import _
from frappe.utils import cint

ROLES = ("HR Manager", "HR User", "Managing Director")

_ALL = ("read", "write", "create", "delete", "report", "export", "print", "email", "share")
_NO_DELETE = ("read", "write", "create", "report", "export", "print", "email", "share")

# doctype -> {permlevel: rights}
GRANTS = {
	"User": {0: _NO_DELETE, 1: ("read", "write")},
	"Role": {0: _NO_DELETE},
	"Role Profile": {0: _ALL, 1: ("read", "write")},
	"User Group": {0: _ALL},
	"User Invitation": {0: _NO_DELETE},
	"Module Profile": {0: _ALL},
	"User Permission": {0: _ALL},
	"Role Permission for Page and Report": {0: ("read", "write", "create", "print", "email", "share")},
	"Permission Inspector": {0: ("read", "write")},
	"Activity Log": {0: ("read", "report", "export", "share")},
	"Access Log": {0: ("read", "report", "export", "print", "share")},
}

# Users sidebar: its Home workspace and the report that works for them (Permitted Documents For User
# calls frappe.only_for("System Manager"); Document Share Report needs DocShare rights)
WORKSPACES = ("Users",)
REPORTS = ("User Doctype Permissions",)

# roles only a System Manager may hand out: they open the whole system
ADMIN_ROLES = {"Administrator", "System Manager", "Script Manager", "Website Manager", "Workspace Manager"}
UNRESTRICTED_ROLES = {"Administrator", "System Manager"}


class AdminRoleError(frappe.PermissionError):
	pass


# ---------------------------------------------------------------------- after_migrate
def execute():
	from frappe.permissions import add_permission

	for doctype, levels in GRANTS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		for role in ROLES:
			if not frappe.db.exists("Role", role):
				continue
			for level, rights in levels.items():
				key = {"parent": doctype, "role": role, "permlevel": level, "if_owner": 0}
				if frappe.db.exists("Custom DocPerm", key):
					continue
				# copies the standard rules to Custom DocPerm first when the DocType has none yet
				add_permission(doctype, role, level, "read")
				frappe.db.set_value("Custom DocPerm", key, {right: 1 for right in rights})
		frappe.clear_cache(doctype=doctype)
	_grant_workspaces()
	_grant_reports()


def _roles_present():
	return [r for r in ROLES if frappe.db.exists("Role", r)]


def _grant_workspaces():
	for ws in WORKSPACES:
		if not frappe.db.exists("Workspace", ws):
			continue
		have = set(frappe.get_all("Has Role", filters={"parent": ws, "parenttype": "Workspace"}, pluck="role"))
		for role in _roles_present():
			if role not in have:
				frappe.get_doc({
					"doctype": "Has Role", "parent": ws, "parenttype": "Workspace", "parentfield": "roles", "role": role,
				}).db_insert()


def _grant_reports():
	for report in REPORTS:
		if not frappe.db.exists("Report", report):
			continue
		name = frappe.db.get_value("Custom Role", {"report": report})
		doc = frappe.get_doc("Custom Role", name) if name else frappe.get_doc({
			"doctype": "Custom Role",
			"report": report,
			"ref_doctype": frappe.db.get_value("Report", report, "ref_doctype"),
			# a Custom Role replaces the report's own roles, so start from them
			"roles": [{"role": r} for r in frappe.get_all("Has Role", filters={"parent": report, "parenttype": "Report"}, pluck="role")],
		})
		missing = [r for r in _roles_present() if r not in {x.role for x in doc.roles}]
		if not missing and name:
			continue
		for role in missing:
			doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)


# ---------------------------------------------------------------------- guards
def is_unrestricted(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(UNRESTRICTED_ROLES & set(frappe.get_roles(user)))


def _roles(doc):
	return {r.role for r in (doc.get("roles") or []) if r.role} if doc else set()


def _refuse(message):
	frappe.throw(message, AdminRoleError, title=_("Only a System Manager can do this"))


def can_change_status(user=None):
	"""A role (not a share of the user's own record) gives write on User."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	from frappe.permissions import get_role_permissions

	return bool(get_role_permissions(frappe.get_meta("User"), user=user).get("write"))


def user_validate(doc, method=None):
	if frappe.flags.in_install or frappe.flags.in_migrate or is_unrestricted():
		return
	before = doc.get_doc_before_save()
	# system code (employee exit, ...) saves with ignore_permissions
	if (
		before
		and cint(before.enabled) != cint(doc.enabled)
		and not doc.flags.ignore_permissions
		and not can_change_status()
	):
		frappe.throw(_("You are not allowed to enable or disable users."), frappe.PermissionError)
	old, new = _roles(before), _roles(doc)
	if before and doc.name != frappe.session.user and old & ADMIN_ROLES:
		_refuse(_("{0} holds {1}; only a System Manager can change this user.").format(
			frappe.bold(doc.name), ", ".join(sorted(old & ADMIN_ROLES))))
	changed = (old ^ new) & ADMIN_ROLES
	if changed:
		_refuse(_("Only a System Manager can give or remove the roles: {0}.").format(", ".join(sorted(changed))))


def role_profile_validate(doc, method=None):
	if frappe.flags.in_install or frappe.flags.in_migrate or is_unrestricted():
		return
	changed = (_roles(doc.get_doc_before_save()) ^ _roles(doc)) & ADMIN_ROLES
	if changed:
		_refuse(_("Only a System Manager can add or remove the roles {0} in a Role Profile.").format(
			", ".join(sorted(changed))))


def role_validate(doc, method=None):
	if frappe.flags.in_install or frappe.flags.in_migrate or is_unrestricted():
		return
	if doc.name in ADMIN_ROLES:
		_refuse(_("Only a System Manager can change the role {0}.").format(frappe.bold(doc.name)))


# ---------------------------------------------------------------------- desk
SIDEBAR = "Users"


def is_user_manager(user=None):
	"""A role (not a share of the user's own record) gives read on User."""
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	from frappe.permissions import get_role_permissions

	return bool(get_role_permissions(frappe.get_meta("User"), user=user).get("read"))


# Link field search and validation: every employee may still pick another user (Assign To, Lead Owner,
# approvers). Matched on the request path, which decides what runs; a "cmd" parameter could be faked.
USER_PICKER_PATHS = {
	f"/api/method/{method}"
	for method in (
		"frappe.desk.search.search_link",
		"frappe.desk.search.search_widget",
		"frappe.client.validate_link_and_fetch",
	)
}


def _is_user_picker():
	request = getattr(frappe.local, "request", None)
	return bool(request) and request.path in USER_PICKER_PATHS


def user_query_conditions(user=None):
	"""User list, count, report and export: a user who is not a user manager gets only their own record.

	Desk User and Employee Self Service have "select" on User for the Link fields, and "select" also
	opens the list, so any employee could list every user."""
	user = user or frappe.session.user
	if is_user_manager(user) or _is_user_picker():
		return ""
	return f"`tabUser`.`name` = {frappe.db.escape(user)}"


@frappe.whitelist()
def get_user_status(names: str | list[str]) -> dict[str, int]:
	"""{user: enabled} for the User list of a user with only "select" on User. Only the users their
	own list shows (user_query_conditions)."""
	return {name: cint(value) for name, value in _visible_users_field(names, "enabled").items()}


@frappe.whitelist()
def get_user_employee_numbers(names: str | list[str]) -> dict[str, str]:
	"""{user: Employee Number, "" when there is none}, for the same users as get_user_status."""
	return {name: value or "" for name, value in _visible_users_field(names, "alt_employee_number").items()}


def _visible_users_field(names, fieldname):
	names = frappe.parse_json(names)
	visible = frappe.get_list("User", filters={"name": ["in", names]}, pluck="name", limit_page_length=0)
	if not visible:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", visible]}, fields=["name", fieldname])
	return {row.name: row[fieldname] for row in rows}


HR_SIDEBAR = "HR & Payroll"
HR_SECTION = "Users & Roles"


def _without_management_links(items):
	"""HR & Payroll items without User / Role Management and their section."""
	return [
		i for i in items
		if not (i.get("link_type") == "DocType" and i.get("link_to") in ("User", "Role"))
		and not (i.get("type") == "Section Break" and i.get("label") == HR_SECTION)
	]


def extend_bootinfo(bootinfo):
	if frappe.session.user == "Guest" or is_user_manager():
		return
	from alantech_erp.setup.sidebar_permissions import _rebuild_routing, _remove_dock_entries

	sidebars = bootinfo.get("module_sidebars") or {}
	removed = {name for name, entry in sidebars.items() if name == SIDEBAR or entry.get("module") == SIDEBAR}
	hr = sidebars.get(HR_SIDEBAR) or {}
	items = _without_management_links(hr.get("items") or [])
	trimmed = len(items) != len(hr.get("items") or [])
	if trimmed:
		hr["items"] = items
	if not removed and not trimmed:
		return
	for name in removed:
		sidebars.pop(name, None)
	_remove_dock_entries(bootinfo, removed)
	_rebuild_routing(bootinfo)


def home_links(section, links):
	"""No User / Role / ... tile or menu entry for a user who only sees their own User record."""
	if is_user_manager():
		return links
	return [
		link for link in links
		if not (link.get("link_type") in ("List", "Form", "New") and link.get("target") in GRANTS)
	]
