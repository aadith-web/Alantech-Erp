"""Roles and role profiles by designation (ClickUp 14yr2e5942j, 14yr2e59435).

Source: designation_permissions.json, generated from alantech_designation_permissions.xlsx
(DocType Matrix + Designation Summary).

* One Role per designation, named exactly as the designation. Where that name is already a role
  (HR Manager, Sales Manager, Purchase Manager, Marketing Manager, Proposal Engineer, Design
  Engineer) the existing role is the designation role.
* One Role Profile per designation, also named as the designation: the designation role plus the
  process roles the old "ALT ..." profile gave it. Process roles are the roles workflows, approvals
  and code check by name (Employee, Leave Approver, Expense Approver, HR User, Sales User,
  Quotation Level 2 Approver, Loan Manager, and HR Manager / Sales Manager / System Manager where
  the old profile had them). Designations point at their profile, and users on an old ALT or
  ERPNext default profile move to it (Employee.on_update keeps this in step afterwards).
* DocType rights on the matrix DocTypes come from the matrix: for each one the full set of
  Custom DocPerm rows is rebuilt as
    - designation roles: the matrix rights (read, write, create, delete, submit, amend; cancel goes
      with amend, submit / cancel / amend only on submittable DocTypes, create / delete not on
      Singles), plus select / report / print / email with read and export / share with write;
      import is kept where the role already had it. Fields at a higher permlevel get read (and
      write with write).
    - System Manager / Administrator / All / Guest / portal roles: unchanged.
    - approval rows the workflows need (Leave Approver on Leave Application ...): unchanged.
    - rights the matrix does not have but the work it gives needs (setup/role_needs.py): what a
      workflow step needs of its role, and the records picked in a form the designation may fill in.
    - every other role: select only, so link fields that point here keep working.
  DocTypes not in the matrix keep their permissions.
* Reports listed for a designation (and General Ledger / Trial Balance, which the matrix lists
  as DocTypes) get the designation role through Role Permission for Page and Report (Custom Role),
  on top of the report's own roles. Workspaces listed (Sales Performance, Company Policies) get it
  in their Roles table.
* Default ERPNext role profiles and the old ALT profiles are deleted once no user is on them.
  Default roles nothing depends on are disabled (DISABLED_ROLES); the rest stay enabled because a
  workflow, a settings field or code in an installed app checks them by name, but they are not
  given to designation users except as process roles.

Runs on every `bench migrate` (after_migrate in hooks.py, after every other permission set-up);
safe to re-run. Roles, Custom DocPerms and reports are kept in step with the spec, so edit the
JSON (or the workbook and regenerate) to change a designation's rights.
"""

import json
import os

import frappe

from alantech_erp.setup import role_needs

SPEC_FILE = os.path.join(os.path.dirname(__file__), "designation_permissions.json")

RIGHTS = ("read", "write", "create", "delete", "submit", "cancel", "amend")
FLAGS = ("select", "report", "export", "import", "print", "email", "share")
PERM_FIELDS = RIGHTS + FLAGS + ("if_owner",)

# never touched: the task keeps these, and Frappe itself depends on them. "All" and "Desk User" are
# not here: every user holds them, so their rows would bypass the matrix (they get select only).
PROTECTED_ROLES = {"Administrator", "System Manager", "Guest", "Website Manager", "Workspace Manager", "Script Manager"}
AUTOMATIC_ROLES = {"All", "Guest", "Desk User"}
# portal users (customer / supplier login) keep their rows
PORTAL_ROLES = {"Customer", "Supplier"}
# self-service: every designation profile holds Employee, and its rows only reach the user's own
# records (permission hooks / Employee user permissions); the matrix lists what a designation adds
SELF_SERVICE_ROLES = {"Employee"}

# Roles a designation profile carries over from its old ALT profile: workflows, approvals and
# code check them by name (see the module docstring).
PROCESS_ROLES = {
	"Employee", "Leave Approver", "Expense Approver", "HR User", "HR Manager", "Sales User", "Sales Manager",
	"Quotation Level 2 Approver", "Loan Manager", "System Manager",
	# the approval steps of Quotation and Purchase Order (sales/approval_routing.py): without them no
	# designation could approve Level 2 / 3 or a Purchase Order
	"Accounts Manager", "Operations Manager Approver", "Finance Manager Approver", "Managing Director Approver",
}
# HR is not the sales roles' work: they have no rights on HR documents. Leave, attendance, claims, payslips and
# so on come from Employee (own records), approving a team's leave or claims from Leave / Expense Approver.
# {HR DocType a sales role had: what Employee has on it at least}. A right a workflow step gives one of these
# roles still applies (setup/role_needs.py).
SALES_ROLES = ("Sales Director", "Sales Manager", "Sales Engineer", "Sales User")
_READ, _FILL = {"read", "print"}, {"read", "write", "create", "print"}
HR_BY_EMPLOYEE = {
	"Attendance": _READ, "Company Policy": _READ, "Disciplinary Case": {"read", "write", "print"},
	"Disciplinary Letter Log": _READ, "Document": _FILL, "Document Type Master": _READ, "Employee Checkin": _FILL,
	"Employee Location": _READ, "Employee Notice Period": _READ, "Expense Claim": _FILL, "Leave Application": _FILL,
	"Loan Rule": _READ, "Salary Slip": _READ, "Session Log": _READ, "Holiday List": {"read"}, "Designation": {"read"},
}
HR_MODULES = ("HR", "Payroll")

ALWAYS = ["Employee"]  # every designation: self-service and the workflows' Employee steps

# Approval rows kept as they are on these DocTypes (workflow transitions need them)
WORKFLOW_ROWS = {
	"Leave Approver": {"Leave Application"},
	"Expense Approver": {"Expense Claim"},
	"Quotation Level 2 Approver": {"Quotation"},
	"Loan Appraiser": {"Loan Application", "Loan"},
	"Loan Officer": {"Loan Application", "Loan"},
	"Loan Processor": {"Loan Application", "Loan"},
	"Loan Underwriter": {"Loan Application", "Loan"},
}

# Matrix rows that are reports, not DocTypes
REPORT_ROWS = {"General Ledger", "Trial Balance"}

# Default roles the designations replace. Disabling a role removes it from every user and profile,
# so a role still held by a user is skipped (and reported) instead. Runs in after_migrate, after the
# apps' fixtures, so Lending's role fixtures (disabled = 0) cannot turn its loan roles back on.
DISABLED_ROLES = [
	# nothing on the site depends on these
	"Academics User", "Delivery Manager", "Delivery User", "Fleet Manager", "Fulfillment User",
	"Knowledge Base Contributor", "Knowledge Base Editor", "Payroll Manager", "Purchase Master Manager",
	"Studio User", "Translator",
	# ERPNext / Frappe defaults with no user: the designation roles carry their rights (ClickUp
	# 14yr2e5942j). Kept enabled, because app code names them: Accounts Manager / Accounts User /
	# Purchase User (sales/approval_routing.py steps and submitter, Loan Disbursement in
	# setup/loan_permissions.py), Stock User / Stock Manager (setup/uniform_issue.py).
	"Analytics", "Auditor", "Dashboard Manager", "Item Manager",
	"Maintenance Manager", "Maintenance User", "Manufacturing Manager", "Manufacturing User",
	"Newsletter Manager", "Projects Manager", "Projects User", "Quality Manager",
	"Report Manager", "Sales Master Manager", "Support Team",
	"Interviewer", "Inbox User", "Flow User", "Employee Self Service", "Customer", "Supplier",
	# Lending's own roles: its Loan Application / Loan Lead workflows are inactive; Loan Manager stays
	"Loan Appraiser", "Loan LOS User", "Loan Officer", "Loan Processor", "Loan Reporter", "Loan Underwriter",
]
# Roles Frappe's test records leave behind; deleted when no user holds them
TEST_ROLE_PREFIX = "_Test Role"

# ERPNext's own default role profiles, replaced by the designation profiles
DEFAULT_PROFILES = ["Accounts", "HR", "Inventory", "Manufacturing", "Purchase", "Sales"]
OLD_PROFILE_PREFIX = "ALT "


def load_spec():
	with open(SPEC_FILE) as f:
		return json.load(f)["designations"]


def _designations(spec):
	"""Designations in the workbook that exist on the site."""
	return [d for d in spec if frappe.db.exists("Designation", d)]


# ---------------------------------------------------------------- roles
def ensure_roles(designations):
	for name in designations:
		if frappe.db.exists("Role", name):
			if frappe.db.get_value("Role", name, "disabled"):
				frappe.db.set_value("Role", name, "disabled", 0)
			continue
		frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(ignore_permissions=True)


def _holders(role):
	return frappe.get_all(
		"Has Role",
		filters={"role": role, "parenttype": "User", "parent": ["not in", ["Administrator", "Guest"]]},
		pluck="parent",
	)


def disable_unused_roles():
	"""Disable DISABLED_ROLES (skipping any still held by a user) and delete leftover test roles."""
	keep = set(load_spec()) | PROTECTED_ROLES | PROCESS_ROLES | AUTOMATIC_ROLES
	held = []
	for role in DISABLED_ROLES:
		if role in keep or not frappe.db.exists("Role", role):
			continue
		doc = frappe.get_doc("Role", role)
		if doc.disabled:
			continue
		users = _holders(role)
		if users:
			held.append(f"{role} ({len(users)})")
			continue
		doc.disabled = 1
		doc.save(ignore_permissions=True)  # Role.disable_role deletes all its Has Role rows (users, reports, pages, profiles)
	for role in frappe.get_all("Role", filters={"name": ["like", f"{TEST_ROLE_PREFIX}%"]}, pluck="name"):
		if not _holders(role):
			frappe.delete_doc("Role", role, ignore_permissions=True, force=True)
	if held:
		print("Designation roles: still held, not disabled:", ", ".join(held))
	return held


def _standard_role_rows(roles):
	"""{(doctype, name): {role}} for the standard Reports, Pages and Workspaces whose app JSON lists
	one of `roles` (disabling a role deletes every Has Role row it had)."""
	import glob

	rows = {}
	for app in frappe.get_installed_apps():
		base = frappe.get_app_path(app)
		for kind in ("report", "page", "workspace"):
			for path in glob.glob(os.path.join(base, "**", kind, "*", "*.json"), recursive=True):
				try:
					with open(path) as f:
						doc = json.load(f)
				except (OSError, ValueError):
					continue
				if not isinstance(doc, dict) or (doc.get("doctype") or "").lower() != kind:
					continue
				wanted = {r.get("role") for r in doc.get("roles") or []} & set(roles)
				if wanted and frappe.db.exists(doc["doctype"], doc["name"]):
					rows.setdefault((doc["doctype"], doc["name"]), set()).update(wanted)
	return rows


def _add_has_role(parenttype, parent, role):
	if frappe.db.exists("Has Role", {"parenttype": parenttype, "parent": parent, "role": role}):
		return False
	frappe.get_doc({
		"doctype": "Has Role", "parent": parent, "parenttype": parenttype, "parentfield": "roles", "role": role,
	}).db_insert()
	return True


def enable_roles(roles):
	"""Enable `roles` again and give back the rows disabling took away: the role on the standard
	Reports, Pages and Workspaces of the installed apps, and on those reports' Custom Roles (a Custom
	Role starts from the report's own roles, see apply_report_roles)."""
	added = 0
	for role in roles:
		if frappe.db.get_value("Role", role, "disabled"):
			frappe.db.set_value("Role", role, "disabled", 0)
	for (doctype, name), wanted in _standard_role_rows(roles).items():
		custom = frappe.db.get_value("Custom Role", {"report": name}) if doctype == "Report" else None
		if doctype == "Page":
			custom = frappe.db.get_value("Custom Role", {"page": name})
		for role in wanted:
			added += _add_has_role(doctype, name, role)
			if custom:
				added += _add_has_role("Custom Role", custom, role)
	frappe.clear_cache()
	return added


# ---------------------------------------------------------------- DocType permissions
def designation_rights(doctype, words):
	"""The rights a matrix cell grants on `doctype`, as {right: 1}."""
	meta = frappe.get_meta(doctype)
	words = set(words)
	if "amend" in words:
		words.add("cancel")  # only a cancelled document can be amended
	if not meta.is_submittable:
		words -= {"submit", "cancel", "amend"}
	if meta.issingle:
		words -= {"create", "delete"}
	rights = {r: 1 for r in RIGHTS if r in words}
	if rights.get("read"):
		rights.update(select=1, report=0 if meta.issingle else 1, print=1, email=1)
	if rights.get("write") or rights.get("create"):
		rights.update(export=0 if meta.issingle else 1, share=1)
	return rights


def _current_rows(doctype):
	"""The DocType's permission rows as Frappe applies them today (custom rows win over standard)."""
	table = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	return frappe.get_all(table, filters={"parent": doctype}, fields=["role", "permlevel", *PERM_FIELDS])


def is_hr(doctype):
	return doctype in HR_BY_EMPLOYEE or frappe.db.get_value("DocType", doctype, "module") in HR_MODULES


def take_hr_from_sales(skip=()):
	"""Rows of the sales roles on HR DocTypes that are not in the matrix (`skip`), standard ones included."""
	from frappe.permissions import setup_custom_perms

	changed = []
	hr = set(HR_BY_EMPLOYEE) | set(frappe.get_all("DocType", filters={"module": ["in", HR_MODULES], "istable": 0}, pluck="name"))
	for doctype in sorted(hr - set(skip)):
		if not frappe.db.exists("DocType", doctype):
			continue
		if not {p.role for p in frappe.get_meta(doctype).permissions} & set(SALES_ROLES):
			continue
		setup_custom_perms(doctype)
		frappe.db.delete("Custom DocPerm", {"parent": doctype, "role": ["in", SALES_ROLES]})
		frappe.clear_cache(doctype=doctype)
		changed.append(doctype)
	return changed


def desired_rows(doctype, grants, needs=None):
	"""All permission rows `doctype` should have. `grants`: {designation role: [rights words]};
	`needs`: {role: {rights}} on top of them (setup/role_needs.py)."""
	meta = frappe.get_meta(doctype)
	levels = sorted({0} | {df.permlevel or 0 for df in meta.fields})
	current = _current_rows(doctype)
	had_import = {(r.role, r.permlevel) for r in current if r.get("import")}
	rows = {}

	def put(role, level, values):
		row = rows.setdefault((role, level), {f: 0 for f in PERM_FIELDS})
		for k, v in values.items():
			row[k] = max(row[k], v or 0)

	for r in current:
		role, level = r.role, r.permlevel or 0
		if role in grants:
			continue  # the matrix decides
		if role in SALES_ROLES and is_hr(doctype):
			continue
		if role in PROTECTED_ROLES or role in PORTAL_ROLES or role in SELF_SERVICE_ROLES:
			put(role, level, {f: r.get(f) for f in PERM_FIELDS})
		elif doctype in WORKFLOW_ROWS.get(role, ()):
			# approvers act on the document (workflow, submit); they do not create or delete it
			put(role, level, {f: r.get(f) for f in PERM_FIELDS if f not in ("create", "delete", "import")})
		elif level == 0 and (r.get("read") or r.get("select")):
			put(role, 0, {"select": 1})  # link fields elsewhere keep working

	for role, words in grants.items():
		rights = designation_rights(doctype, words)
		if not rights:
			continue
		if (role, 0) in had_import and rights.get("create"):
			rights["import"] = 1
		put(role, 0, rights)
		for level in levels[1:]:
			put(role, level, {"read": rights.get("read", 0), "write": rights.get("write", 0)})

	for role, rights in (needs or {}).items():
		put(role, 0, {r: 1 for r in rights})

	return {k: v for k, v in rows.items() if any(v[f] for f in RIGHTS + FLAGS)}


def apply_doctype_permissions(spec, designations, needs=None):
	"""Rebuild the Custom DocPerm rows of every matrix DocType whose rows differ from the spec."""
	grants = {}
	for d in designations:
		for doctype, words in spec[d]["doctypes"].items():
			grants.setdefault(doctype, {})[d] = words

	changed = []
	for doctype, by_role in sorted(grants.items()):
		if doctype in REPORT_ROWS or not frappe.db.exists("DocType", doctype):
			continue
		if frappe.get_meta(doctype).istable:
			continue
		want = desired_rows(doctype, by_role, (needs or {}).get(doctype))
		have = {
			(r.role, r.permlevel or 0): {f: r.get(f) or 0 for f in PERM_FIELDS}
			for r in frappe.get_all("Custom DocPerm", filters={"parent": doctype}, fields=["role", "permlevel", *PERM_FIELDS])
		}
		if have == want:
			continue
		frappe.db.delete("Custom DocPerm", {"parent": doctype})
		for (role, level), values in sorted(want.items()):
			frappe.get_doc({
				"doctype": "Custom DocPerm",
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": level,
				**values,
			}).db_insert()
		frappe.clear_cache(doctype=doctype)
		changed.append(doctype)
	return changed


# ---------------------------------------------------------------- reports and workspaces
def apply_report_roles(spec, designations):
	"""Designation roles on the reports listed for them (Role Permission for Page and Report)."""
	wanted = {}
	for d in designations:
		reports = list(spec[d]["reports"])
		reports += [r for r in REPORT_ROWS if "read" in spec[d]["doctypes"].get(r, [])]
		for report in reports:
			wanted.setdefault(report, set()).add(d)

	for report, roles in wanted.items():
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
		have = {r.role for r in doc.roles}
		missing = sorted(roles - have)
		if not missing and name:
			continue
		for role in missing:
			doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)


def apply_workspace_roles(spec, designations):
	wanted = {}
	for d in designations:
		for ws in spec[d]["workspaces"]:
			wanted.setdefault(ws, set()).add(d)
	for ws, roles in wanted.items():
		if not frappe.db.exists("Workspace", ws):
			continue
		have = set(frappe.get_all("Has Role", filters={"parent": ws, "parenttype": "Workspace"}, pluck="role"))
		if not have:
			continue  # a workspace with no roles is open to everyone already
		for i, role in enumerate(sorted(roles - have), start=len(have) + 1):
			frappe.get_doc({
				"doctype": "Has Role", "parent": ws, "parenttype": "Workspace", "parentfield": "roles",
				"role": role, "idx": i,
			}).db_insert()


# ---------------------------------------------------------------- role profiles and users
def _old_profile_roles():
	"""Designation -> roles of the profile org_structure gave it (with access.py's extra roles)."""
	from alantech_erp import org_structure
	from alantech_erp.setup.access import EXTRA_PROFILE_ROLES

	out = {}
	for designation, _reports_to, _dept, profile in org_structure.DESIGNATIONS:
		out[designation] = set(org_structure.ROLE_PROFILES.get(profile, [])) | set(EXTRA_PROFILE_ROLES.get(profile, []))
	return out


def profile_roles(designation, old_roles=None):
	"""Designation role first, then Employee and the process roles the old profile had."""
	old = (old_roles if old_roles is not None else _old_profile_roles()).get(designation, set())
	roles = [designation, *ALWAYS, *sorted((old & PROCESS_ROLES) - {designation, *ALWAYS})]
	return [r for r in dict.fromkeys(roles) if frappe.db.exists("Role", r)]


def ensure_profiles(designations):
	old = _old_profile_roles()
	for designation in designations:
		roles = profile_roles(designation, old)
		if frappe.db.exists("Role Profile", designation):
			doc = frappe.get_doc("Role Profile", designation)
			if [r.role for r in doc.roles] == roles:
				continue
			doc.set("roles", [])
		else:
			doc = frappe.new_doc("Role Profile")
			doc.role_profile = designation
		for role in roles:
			doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)
	for designation in designations:  # Designation > Role Profile (read by Employee.on_update)
		if frappe.db.get_value("Designation", designation, "alt_role_profile") != designation:
			frappe.db.set_value("Designation", designation, "alt_role_profile", designation, update_modified=False)


def is_managed_profile(name):
	"""Profiles this module may replace on a user: old ALT ones, ERPNext defaults, designation ones."""
	return (
		name.startswith(OLD_PROFILE_PREFIX)
		or name in DEFAULT_PROFILES
		or bool(frappe.db.exists("Designation", {"alt_role_profile": name}))
	)


def _user_profiles(user):
	return frappe.get_all("User Role Profile", filters={"parent": user, "parenttype": "User"}, pluck="role_profile")


def set_user_profile(user, profile):
	"""Put `user` on `profile` unless a profile this module does not manage was set by hand."""
	if not user or user in ("Administrator", "Guest") or not frappe.db.exists("Role Profile", profile):
		return False
	current = _user_profiles(user)
	if current == [profile] or any(not is_managed_profile(p) for p in current):
		return False
	doc = frappe.get_doc("User", user)
	doc.set("role_profiles", [{"role_profile": profile}])
	doc.flags.ignore_permissions = True
	doc.save()
	return True


def _gains_only(user, designation):
	"""A user without a profile: applying the designation profile only adds roles."""
	have = set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role")) - AUTOMATIC_ROLES
	return have <= set(profile_roles(designation))


def users_left_out(designations):
	"""Active employees' users the move skipped: no profile and roles the profile would remove."""
	out = []
	for emp in frappe.get_all("Employee", filters={"user_id": ["is", "set"], "designation": ["in", designations],
			"status": "Active"}, fields=["user_id", "designation"]):
		if emp.user_id in ("Administrator", "Guest"):
			continue
		if not _user_profiles(emp.user_id) and not _gains_only(emp.user_id, emp.designation):
			out.append(emp.user_id)
	return out


def move_users(designations):
	moved = 0
	for emp in frappe.get_all(
		"Employee",
		filters={"user_id": ["is", "set"], "designation": ["in", designations], "status": "Active"},
		fields=["user_id", "designation"],
	):
		if not _user_profiles(emp.user_id) and not _gains_only(emp.user_id, emp.designation):
			continue  # roles given by hand that the profile would take away: left for HR
		if set_user_profile(emp.user_id, emp.designation):
			moved += 1

	# Still on an old ALT profile (no active employee, e.g. a test login or a relieved employee):
	# the employee's designation whatever the status, else the one designation that profile was for.
	from alantech_erp import org_structure

	by_old = {}
	for designation, _r, _d, old in org_structure.DESIGNATIONS:
		by_old.setdefault(old, []).append(designation)
	for row in frappe.get_all("User Role Profile", filters={"role_profile": ["like", f"{OLD_PROFILE_PREFIX}%"], "parenttype": "User"},
			fields=["parent", "role_profile"]):
		designation = frappe.db.get_value("Employee", {"user_id": row.parent}, "designation")
		if designation not in designations:
			candidates = [d for d in by_old.get(row.role_profile, []) if d in designations]
			designation = candidates[0] if len(candidates) == 1 else None
		if designation and set_user_profile(row.parent, designation):
			moved += 1
	return moved


def remove_old_profiles():
	"""ALT profiles and ERPNext's default profiles, once no user is on them."""
	removed, kept = [], []
	for name in frappe.get_all("Role Profile", pluck="name"):
		if not (name.startswith(OLD_PROFILE_PREFIX) or name in DEFAULT_PROFILES):
			continue
		if frappe.db.exists("User Role Profile", {"role_profile": name}) or frappe.db.exists(
			"Designation", {"alt_role_profile": name}
		):
			kept.append(name)
			continue
		frappe.delete_doc("Role Profile", name, ignore_permissions=True, force=True)
		removed.append(name)
	return removed, kept


# ---------------------------------------------------------------- after_migrate
def execute():
	if not frappe.db.get_value("Company", {}, "name"):
		return  # fresh site: org_structure has not created the designations yet
	spec = load_spec()
	designations = _designations(spec)
	ensure_roles(designations)
	needs = role_needs.collect(spec, designations)
	for doctype, rights in HR_BY_EMPLOYEE.items():
		if frappe.db.exists("DocType", doctype):
			needs.setdefault(doctype, {}).setdefault("Employee", set()).update(rights)
	changed = apply_doctype_permissions(spec, designations, needs)
	matrix = {dt for d in designations for dt in spec[d]["doctypes"]}
	changed += take_hr_from_sales(matrix)
	changed += role_needs.grant({dt: roles for dt, roles in needs.items() if dt not in matrix})
	apply_report_roles(spec, designations)
	apply_workspace_roles(spec, designations)
	ensure_profiles(designations)
	moved = move_users(designations)
	removed, kept = remove_old_profiles()
	disable_unused_roles()
	frappe.clear_cache()
	unheld = role_needs.approver_roles_without_designation(designations)
	if unheld:
		print("Designation roles: approver roles no designation has:", ", ".join(unheld))
	left_out = users_left_out(designations)
	if left_out:
		print("Designation roles: not moved (roles given by hand):", ", ".join(left_out))
	print(
		f"Designation roles: {len(designations)} | DocTypes re-permissioned: {len(changed)} | "
		f"users moved: {moved} | old profiles removed: {len(removed)}"
		+ (f" | still in use: {', '.join(kept)}" if kept else "")
	)
