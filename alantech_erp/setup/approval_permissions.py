# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approvers can open the documents they approve, and the parties on them.

Each approval step of a workflow names an approver role (sales/approval_routing.py). An approver who is not
already allowed on the document (for example Accounts User on a Quotation) cannot open it from the
approval link, and the workflow's save of an approval needs WRITE on the doctype as well. So every
approver role of an enabled flow gets READ and WRITE (no create or delete) on the flow's document
type. The workflow's allow_edit still limits what the approver can change: only in the state they
approve.

Saving a quotation also reads its customer, items and taxes (ERPNext fills them in as the saving user),
so the approver roles of a flow also get READ on the link doctypes in RELATED_READ.

execute() (after_migrate) adds the missing rows, and sets write on the rows it created earlier as
read-only. Other rows changed in Role Permissions Manager are kept, and the standard permissions of
the doctype are copied first so they keep applying.
"""

import frappe

# read on the linked records ERPNext loads when it saves the document (party details, items, taxes)
RELATED_READ = {
	"Quotation": (
		"Customer",
		"Item",
		"Item Group",
		"Item Price",
		"Price List",
		"Sales Taxes and Charges Template",
		"Sales Taxes and Charges",
		"Address",
		"Contact",
	),
}


def execute():
	from alantech_erp.sales.approval_routing import flows

	for doctype, states in flows().items():
		roles = sorted({step.get("role") for step in states.values() if step.get("role")})
		for role in roles:
			_grant(doctype, role, write=1)
			for related in RELATED_READ.get(doctype, ()):
				_grant(related, role, write=0)


def _grant(doctype, role, write):
	from frappe.permissions import setup_custom_perms

	if not frappe.db.exists("DocType", doctype) or not frappe.db.exists("Role", role):
		return
	existing = frappe.db.get_value(
		"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}, ["name", "read", "write"], as_dict=True
	)
	if existing:
		if write and existing.read and not existing.write:  # read-only row from an earlier run
			frappe.db.set_value("Custom DocPerm", existing.name, "write", 1)
			frappe.clear_cache(doctype=doctype)
		return
	if not frappe.db.exists("Custom DocPerm", {"parent": doctype}):
		setup_custom_perms(doctype)  # first custom row: copy the standard ones so they keep applying
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
			return
	frappe.get_doc(
		{
			"doctype": "Custom DocPerm",
			"parent": doctype,
			"parenttype": "DocType",
			"parentfield": "permissions",
			"role": role,
			"permlevel": 0,
			"read": 1,
			"write": write,
			"create": 0,
		}
	).insert(ignore_permissions=True)
	frappe.clear_cache(doctype=doctype)
