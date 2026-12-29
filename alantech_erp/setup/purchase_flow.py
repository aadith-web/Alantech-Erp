"""Purchase Order approval by band (approval matrix, Purchase Module).

The steps and band limits are in the Approval Steps table of the workflow ALT Purchase Order Approval,
created once with the default bands. Its states and transitions are built from the steps on every save
(setup/approval_workflow.py), so changing a band limit or a step there takes effect at once.

Default bands, base grand total (company currency):
  up to 10,000                  Operations Manager (picked on the PO)
  above 10,000 up to 1,50,000   Operations Manager, then Finance Manager
  above 1,50,000                Operations Manager, Finance Manager, then Managing Director
Reject at any step returns the PO to the buyer (Purchase User), who resubmits.

Runs on every `bench migrate` (after_migrate in hooks.py).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

from alantech_erp.sales.approval_routing import DEFAULT_FLOWS
from alantech_erp.setup.approval_permissions import execute as approver_permissions
from alantech_erp.setup.approval_workflow import BAND_FIELD, sync_workflow

DOCTYPE = "Purchase Order"
_LOCKED_WHILE_WAITING = "[" + ", ".join(f"'{s}'" for s in DEFAULT_FLOWS[DOCTYPE]) + "].includes(doc.workflow_state)"

CUSTOM_FIELDS = {
	"Supplier": [
		{
			"fieldname": "alt_udyam_id",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"label": "Udyam ID",
			"fieldtype": "Data",
			"insert_after": "gst_category",
			"depends_on": "eval:doc.gst_category!='Overseas'",
			"description": "Udyam Registration Number (MSME), e.g. UDYAM-XX-00-0000000. Not for overseas suppliers.",
			"placeholder": "Enter Udyam ID",
		},
	],
	# RFQ mandatory before PO (purchase/rfq_rule.py)
	"Company": [
		{
			"fieldname": "alt_require_rfq_before_po",
			"label": "Require RFQ before Purchase Order",
			"fieldtype": "Check",
			"default": "1",
			"insert_after": "country",
		},
	],
	"Item": [
		{
			"fieldname": "alt_rfq_exempt",
			"label": "Exempt from RFQ Rule",
			"fieldtype": "Check",
			"insert_after": "is_stock_item",
		},
	],
	DOCTYPE: [
		{
			"fieldname": "alt_ops_manager",
			"label": "Operations Manager (Approver)",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "supplier_name",
			"description": "Pick the Operations Manager who approves this purchase order (any in the company)",
			"read_only_depends_on": f"eval:doc.docstatus > 0 || {_LOCKED_WHILE_WAITING}",
		},
		{
			"fieldname": "alt_level_1_user",
			"label": "Level 1 Approver (Acting)",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_ops_manager",
			"description": "The Operations Manager who acts now: the one picked above, or their cover while away",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": BAND_FIELD,
			"label": "Approval Band",
			"fieldtype": "Int",
			"insert_after": "alt_level_1_user",
			"description": "Set from the base grand total when the PO is saved as a draft (approval steps of the workflow)",
			"read_only": 1,
			"no_copy": 1,
		},
	],
}


def execute():
	if not frappe.db.exists("DocType", DOCTYPE):
		return  # ERPNext not installed on this site

	create_custom_fields(CUSTOM_FIELDS, update=True)
	_create_roles()
	sync_workflow(DOCTYPE)  # workflow with its approval steps
	approver_permissions()  # approvers can open the purchase orders they approve
	_allow_rfq_setting()
	frappe.db.commit()


def _allow_rfq_setting():
	"""Purchase Manager turns "Require RFQ before Purchase Order" on or off on the Company."""
	add_permission("Company", "Purchase Manager", 0)  # keeps the other roles' rights
	update_permission_property("Company", "Purchase Manager", 0, "write", 1)


def _create_roles():
	for step in DEFAULT_FLOWS[DOCTYPE].values():
		role = step["role"]
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)