# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Rights a role needs for work it is already given, on top of the designation matrix.

setup/designation_roles.py sets the rights from the workbook. The workbook lists the documents of each
designation, but not everything those documents take:

  workflow steps   an active Workflow lets a role take a step: read and write, and submit / cancel when
                   the step submits / cancels. (Quotation: Sales User sends to the client; Leave
                   Application: HR Manager cancels an approved leave.)
  approvers        read on the party, items and taxes that are read when an approval is saved
  approval steps   `select` on what the document points to, for the roles of a workflow built from steps
  link fields      `select` (pick it in a field; not open it, not its list) on the master records the
                   forms a designation may fill in point to, e.g. Account in a Journal Entry
  party address    read, write and create on Address with a form in PARTY_FORMS: a customer made from a lead
                   could not be saved without it
  items            read on Item with a form that has item rows, read on Payment Terms Template with a
                   payment schedule: ERPNext reads them when they are picked

  full CRM         Sales Director creates, changes and deletes every CRM record (CRM_DOCTYPES): the sidebar
                   workbook says so, the DocType matrix lacked it for some. Not Commission Ledger Entry:
                   the system writes it. Submit, cancel and amend stay as the matrix and workflows give them
  admin delete     System Manager deletes a Lead (duplicates, test entries). Frappe offers Delete, also to
                   Administrator, only when a role has the right, and the workbook gives it to none

  assets           ERPNext lets Accounts User and Quality Manager make an Asset, and no designation has those
                   roles: only Administrator could, so HR had nothing to give. Accounts Head and Finance
                   Manager create, submit and cancel assets, post their depreciation, scrap them and add the
                   cost of a repair; Accounts Executive prepares an asset as a draft. HR keeps read

Rights are only added. Nothing but party address and the last three gives create or delete, and submitting or cancelling a Quotation or
Purchase Order works through the workflow's steps only (sales/workflow_guard.py). Self-service rows
(Employee) are left alone. Recalculated on every migrate, so a changed workflow is followed.
"""

import frappe
from frappe.utils import cint

ACT = {"select", "read", "write", "report", "print", "email"}
LOOK = {"select", "read"}
SELF_SERVICE = {"Employee", "All", "Desk User", "Guest"}

# A quotation the client wants changed is cancelled by the workflow and amended by the same person
MORE = {("Quotation", "Sales User"): {"amend"}, ("Quotation", "Sales Manager"): {"amend"}}

ADMIN_DELETES = ("Lead",)

FULL = {"select", "read", "write", "create", "delete", "report", "export", "print", "email", "share"}
CRM_ROLES = ("Sales Director",)
CRM_DOCTYPES = (
	# the Sales & CRM sidebar
	"Assignment Rule", "Lead", "Customer", "Contact", "Address", "UTM Source", "Industry Type",
	"Sub Assembly", "Plant Assembly", "Estimation", "Technical Offer", "Quotation", "Approval Delegation",
	"Opportunity", "Sales Order", "ToDo", "Event", "Sales Activity", "Communication", "Appointment",
	"Campaign", "Sales Forecast", "Commission Plan", "Commission Payout", "Sales Partner", "Sales Person",
	"Sales Stage", "Territory", "Customer Group",
	# picked in or made from those forms
	"Lead Enquiry", "Lead Source", "UTM Medium", "UTM Campaign", "Market Segment", "Opportunity Type",
	"Opportunity Lost Reason", "Quotation Lost Reason", "Competitor", "Prospect", "Email Campaign",
	"Sales Partner Type", "Contract", "Contract Template",
)

KEEP = {"select", "read", "write", "create", "submit", "cancel", "amend", "report", "export", "print", "email"}
DRAFT = {"select", "read", "write", "create", "report", "print", "email"}
ASSET_RIGHTS = {
	**dict.fromkeys(("Accounts Head", "Finance Manager"), {
		"Asset": KEEP,
		"Asset Depreciation Schedule": KEEP,
		"Asset Repair": KEEP,
		"Location": DRAFT,
		"Asset Activity": LOOK,
		"Asset Category": LOOK,
		"Company": LOOK,  # the form fetches from it
		"Item": LOOK,
		"Purchase Receipt": LOOK,
		"Purchase Invoice": LOOK,
	}),
	"Accounts Executive": {
		"Asset": DRAFT,
		"Asset Depreciation Schedule": LOOK,
		"Asset Category": LOOK,
		"Company": LOOK,  # the form fetches from it
		"Item": LOOK,
		"Purchase Receipt": LOOK,
		"Purchase Invoice": LOOK,
	},
}

APPROVER_READS = {
	"Quotation": ("Customer", "Item", "Item Group", "Item Price", "Price List", "Sales Taxes and Charges Template",
		"Item Tax Template", "Address", "Contact", "Approval Request"),
	"Purchase Order": ("Supplier", "Item", "Item Group", "Purchase Taxes and Charges Template", "Item Tax Template", "Address", "Contact",
		"Approval Request"),
}

PARTY_READS = {
	"Customer", "Supplier", "Address", "Contact", "Price List", "Sales Taxes and Charges Template",
	"Purchase Taxes and Charges Template",
}
ITEM_READS = {"Item", "Item Group", "Item Price", "Item Tax Template"}

# Who fills these in makes their addresses too; saving a customer reads its primary address (Contact is open to all)
PARTY_FORMS = ("Lead", "Customer")

# Link targets that are not master data to pick from, or say more than a name
NOT_PICKED = {
	"User", "Role", "DocType", "Workflow State", "Email Account", "Auto Repeat", "Lead", "Issue", "Asset", "POS Profile",
}
# An employee's own claim: the accounts are filled in by Accounts
NOT_IN = {("Expense Claim", "Account"), ("Expense Claim", "Delivery Trip")}


def collect(spec, designations):
	"""{doctype: {role: {rights}}}"""
	needs = {}

	def add(doctype, role, rights):
		if role in SELF_SERVICE or not frappe.db.exists("Role", role):
			return
		needs.setdefault(doctype, {}).setdefault(role, set()).update(rights)

	_workflow_steps(add)
	_approvers(add)
	_step_forms(add)
	_forms(spec, designations, add)
	for doctype in ADMIN_DELETES:
		add(doctype, "System Manager", {"delete"})
	for doctype in CRM_DOCTYPES:
		if frappe.db.exists("DocType", doctype) and not frappe.get_meta(doctype).istable:
			for role in CRM_ROLES:
				add(doctype, role, FULL)
	_assets(add)
	return needs


def _assets(add):
	"""The accounts designations and the assets (ASSET_RIGHTS), with what the asset forms point to"""
	for role, doctypes in ASSET_RIGHTS.items():
		for doctype, rights in doctypes.items():
			if not frappe.db.exists("DocType", doctype):
				continue
			if not frappe.get_meta(doctype).is_submittable:
				rights = rights - {"submit", "cancel", "amend"}
			add(doctype, role, rights)
			if doctype in ("Asset", "Asset Repair"):
				for target in _link_targets(doctype)[0]:
					add(target, role, {"select"})


ASSET_REPORTS = ("Fixed Asset Register", "Asset Depreciation Ledger", "Asset Depreciations and Balances")


def asset_reports():
	"""after_migrate, after designation_roles: ERPNext opens these to Accounts User only, which nobody has."""
	from alantech_erp.setup.designation_roles import _add_has_role

	for report in ASSET_REPORTS:
		if not frappe.db.exists("Report", report):
			continue
		for role in ("Accounts Head", "Finance Manager"):
			if frappe.db.exists("Role", role):
				_add_has_role("Report", report, role)
				custom = frappe.db.get_value("Custom Role", {"report": report})  # replaces the report's own roles
				if custom:
					_add_has_role("Custom Role", custom, role)

def _workflow_steps(add, only=None):
	for name in [only] if only else frappe.get_all("Workflow", filters={"is_active": 1}, pluck="name"):
		workflow = frappe.get_doc("Workflow", name)
		doctype = workflow.document_type
		if not frappe.db.exists("DocType", doctype):
			continue
		submittable = frappe.get_meta(doctype).is_submittable
		status = {s.state: cint(s.doc_status) for s in workflow.states}
		for step in workflow.transitions:
			rights = set(ACT)
			if submittable and status.get(step.next_state) == 1:
				rights.add("submit")
			elif submittable and status.get(step.next_state) == 2:
				rights.add("cancel")
			add(doctype, step.allowed, rights | MORE.get((doctype, step.allowed), set()))


def approver_roles():
	"""{doctype: {role}} of the approval steps set in the workflows."""
	from alantech_erp.sales.approval_routing import flows

	from alantech_erp.setup.approval_workflow import full_approver_role

	return {
		dt: {s["role"] for s in states.values() if s.get("role")} | ({full_approver_role(dt)} - {None})
		for dt, states in flows().items()
	}


def _read_on_save(doctype):
	"""What approving another transaction reads: its party, items and tax template, where it has them."""
	if not frappe.db.exists("DocType", doctype):
		return ()
	meta = frappe.get_meta(doctype)
	links = {f.options for f in meta.get_link_fields()}
	items = any(
		f.options == "Item" for t in meta.get_table_fields() for f in frappe.get_meta(t.options).get_link_fields()
	)
	wanted = {"Approval Request"} | (links & PARTY_READS)
	return sorted(wanted | (ITEM_READS if items or "Item" in links else set()))


def _approvers(add, only=None):
	for doctype, roles in approver_roles().items():
		if only and doctype != only:
			continue
		for target in APPROVER_READS.get(doctype) or _read_on_save(doctype):
			if frappe.db.exists("DocType", target):
				for role in roles:
					add(target, role, LOOK)


def _step_forms(add, only=None):
	"""Every role of a workflow built from Approval Steps on another transaction (setup/approval_steps.py):
	pick the accounts, warehouses and so on that ERPNext checks when the document is saved."""
	filters = {"is_active": 1, "alt_built_from_steps": 1, "document_type": ["not in", list(APPROVER_READS)]}
	if only:
		filters["name"] = only
	if not frappe.db.has_column("Workflow", "alt_built_from_steps"):
		return
	for name in frappe.get_all("Workflow", filters=filters, pluck="name"):
		workflow = frappe.get_doc("Workflow", name)
		roles = {t.allowed for t in workflow.transitions}
		for target in _link_targets(workflow.document_type)[0]:
			for role in roles:
				add(target, role, {"select"})


def _link_targets(doctype):
	"""({doctypes picked in the form}, has item rows, has a payment schedule)"""
	meta = frappe.get_meta(doctype)
	fields = [(f, False) for f in meta.fields]
	for table in meta.get_table_fields():
		if not table.hidden:
			fields += [(f, True) for f in frappe.get_meta(table.options).fields]
	targets, items = set(), False
	for f, in_row in fields:
		if f.fieldtype != "Link" or not f.options or f.hidden or f.read_only or f.permlevel:
			continue
		if f.options == "Item" and in_row:
			items = True
		if f.options in NOT_PICKED or (doctype, f.options) in NOT_IN or not frappe.db.exists("DocType", f.options):
			continue
		target = frappe.get_meta(f.options)
		if not (target.istable or target.is_submittable or target.issingle):
			targets.add(f.options)
	return targets, items, bool(meta.get_field("payment_schedule"))


def _forms(spec, designations, add):
	from alantech_erp.setup.designation_roles import profile_roles

	cache, open_to = {}, {}
	for designation in designations:
		roles = set(profile_roles(designation)) | {"All", "Desk User"}
		for doctype, words in spec[designation]["doctypes"].items():
			if not {"write", "create"} & set(words) or not frappe.db.exists("DocType", doctype):
				continue
			if doctype not in cache:
				cache[doctype] = _link_targets(doctype)
			targets, items, payment_schedule = cache[doctype]
			for target in targets:
				if target not in open_to:
					open_to[target] = {p.role for p in frappe.get_meta(target).permissions if not p.permlevel and (p.read or p.select)}
				# another role of the designation's profile already has it
				if designation in open_to[target] or not roles & open_to[target]:
					add(target, designation, {"select"})
			if items:
				add("Item", designation, LOOK)
			if payment_schedule:
				add("Payment Terms Template", designation, LOOK)
			if doctype in PARTY_FORMS:
				add("Address", designation, ACT | {"create"})


def grant(needs):
	"""Add the missing rights on DocTypes outside the matrix; other rows and rights stay as they are."""
	from frappe.permissions import setup_custom_perms

	changed = []
	for doctype, roles in sorted(needs.items()):
		missing = {}
		for role, rights in roles.items():
			rows = [p for p in frappe.get_meta(doctype).permissions if p.role == role and not p.permlevel]
			lacking = {r for r in rights if not any(p.get(r) for p in rows)}
			# only a listing flag is lacking (report / print / email): the role's row was set that way
			if lacking - (ACT - {"read", "write", "select"}) - ({"select"} if any(p.read for p in rows) else set()):
				missing[role] = lacking
		if not missing:
			continue
		setup_custom_perms(doctype)  # copies the standard rows first, so they keep applying
		for role, rights in sorted(missing.items()):
			values = {r: 1 for r in rights}
			name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0})
			if name:
				frappe.db.set_value("Custom DocPerm", name, values, update_modified=False)
				continue
			row = dict.fromkeys(("read", "write", "create", "delete", "submit", "cancel", "amend", "select", "report",
				"export", "import", "share", "print", "email"), 0)
			frappe.get_doc({
				"doctype": "Custom DocPerm", "parent": doctype, "parenttype": "DocType", "parentfield": "permissions",
				"role": role, "permlevel": 0, **row, **{r: 1 for r in roles[role]},
			}).db_insert()
		frappe.clear_cache(doctype=doctype)
		changed.append(doctype)
	return changed


def workflow_saved(workflow, method=None):
	"""Workflow on_update: a role picked in an approval workflow gets its rights now, not at the next migrate."""
	if frappe.flags.in_install or not workflow.is_active or not workflow.get("alt_approval_steps"):
		return
	needs = {}

	def add(doctype, role, rights):
		if role not in SELF_SERVICE and frappe.db.exists("Role", role):
			needs.setdefault(doctype, {}).setdefault(role, set()).update(rights)

	_workflow_steps(add, workflow.name)
	_approvers(add, workflow.document_type)
	_step_forms(add, workflow.name)
	grant(needs)


def approver_roles_without_designation(designations):
	"""Approver roles of the workflows that no designation profile and no user has: nobody could approve."""
	from alantech_erp.setup.designation_roles import _holders, profile_roles

	held = {r for d in designations for r in profile_roles(d)}
	return sorted({r for roles in approver_roles().values() for r in roles if r not in held and not _holders(r)})
