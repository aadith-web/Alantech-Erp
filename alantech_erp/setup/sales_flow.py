"""Sales flow setup: Quotation approval workflow and the CRM fields (Alantech CRM requirements).

Lead -> Customer (Company / Individual) -> Estimation (optional, Sales Manager) -> Technical Offer
-> Quotation
  Level 1: the creator's Sales Manager (Sales Person tree) approves every quotation before it is sent
  Level 2: above the limit in Selling Settings, the Sales Director above the creator also approves
  Reject (either level) needs remarks; the salesperson resubmits and it starts again at Level 1
  Client: accepts / asks for revision / rejects (recorded by the salesperson)
-> Sales Order (only from a Client Approved quotation, with the client's LPO)
Deal: made from the Customer (sales/deal_flow.py); its amount and Sales Stage follow the
quotation (the Alantech sales stages replace ERPNext's pre-quote ones such as Prospecting).
Prospect: not used (sales/prospect.py); left to System Managers only.
Customer: Tax Type Local (GSTIN + GST address mandatory) or Overseas (sales/customer.py); Mobile No
and Email ID mandatory and unique, Company / Individual rules (CRM-F04, sales/customer_unique.py).

Runs on every `bench migrate` (see after_migrate in hooks.py). Safe to re-run: the workflow is
created once and then left alone, so changes made in the Workflow form are kept. A workflow
created by an older version of this file (without Level 2, or approving by role only instead of
by the sales hierarchy) is upgraded once.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, cstr

from alantech_erp.sales import (
	APPROVED,
	CLIENT_APPROVED,
	DRAFT,
	LEVEL_1,
	LEVEL_2,
	LEVEL_3,
	LEVEL_2_LIMIT_FIELD,
	LEVEL_2_ROLE,
	LOST,
	LOST_AS_FIELD,
	LOST_STAGES,
	PENDING_LEVEL_2,
	PENDING_MD,
	PENDING_MANAGER,
	PENDING_STATES,
	REJECT_ACTION,
	REJECTED,
	REVISION_REQUESTED,
	SALES_MANAGER,
	SALES_STAGES,
	SALES_USER,
	SENT_TO_CLIENT,
	STAGE_DRAFT,
	TAX_LOCAL,
	TAX_OVERSEAS,
	TAX_TYPE_FIELD,
	WORKFLOW_NAME,
)

_APPROVAL_FIELD = {"read_only": 1, "no_copy": 1, "allow_on_submit": 1}

CUSTOM_FIELDS = {
	# Lead: first column of Address & Contacts; saved to the lead's Address (sales/lead.py address_on_update)
	"Lead": [
		{
			"fieldname": "address_line1",
			"label": "Address Line 1",
			"fieldtype": "Data",
			"insert_after": "address_section",
		},
	],
	"Quotation": [
		{
			"fieldname": "alt_estimation",
			"label": "Estimation",
			"fieldtype": "Link",
			"options": "Estimation",
			"insert_after": "opportunity",
			"read_only_depends_on": "eval:doc.docstatus > 0",
			"search_index": 1,
		},
		{
			"fieldname": "alt_technical_offer",
			"label": "Technical Offer",
			"fieldtype": "Link",
			"options": "Technical Offer",
			"insert_after": "alt_estimation",
			"read_only_depends_on": "eval:doc.docstatus > 0",
			"description": "Printed with the quotation (print format Alantech Proposal)",
		},
		# Approval trail (set by alantech_erp.sales.quotation, never typed in)
		{
			"fieldname": "alt_approval_section",
			"label": "Approval",
			"fieldtype": "Section Break",
			"insert_after": "utm_content",
			"collapsible": 1,
			"collapsible_depends_on": "eval:doc.alt_rejection_remarks",
		},
		{
			"fieldname": "alt_approval_level",
			"label": "Approval Required",
			"fieldtype": "Select",
			"options": f"\n{LEVEL_1}\n{LEVEL_2}\n{LEVEL_3}",
			"insert_after": "alt_approval_section",
			"in_standard_filter": 1,
			"description": "Approval steps by the grand total (company currency), from the workflow's approval steps",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_rejection_remarks",
			"label": "Rejection Remarks",
			"fieldtype": "Small Text",
			"insert_after": "alt_approval_level",
			"depends_on": "eval:doc.alt_rejection_remarks",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_rejected_by",
			"label": "Rejected By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_rejection_remarks",
			"depends_on": "eval:doc.alt_rejected_by",
			**_APPROVAL_FIELD,
		},
		{
			# picked at Client Rejected (sales/quotation.py set_client_rejection): the Deal's Sales Stage
			"fieldname": LOST_AS_FIELD,
			"label": "Lost As",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(LOST_STAGES),
			"insert_after": "order_lost_reason",
			"depends_on": f"eval:doc.{LOST_AS_FIELD}",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_sales_person",
			"label": "Sales Person (Creator)",
			"fieldtype": "Link",
			"options": "Sales Person",
			"insert_after": "alt_rejected_by",
			"in_standard_filter": 1,
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_sales_manager",
			"label": "Sales Manager (Approver)",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "order_type",
			"description": "Pick the Sales Manager who approves this quotation (any Sales Manager in the company)",
			"read_only_depends_on": "eval:doc.docstatus > 0 || [" + ", ".join(f"'{s}'" for s in PENDING_STATES) + "].includes(doc.workflow_state)",
			"in_standard_filter": 1,
		},
		{
			"fieldname": "alt_level_1_user",
			"label": "Level 1 Approver (Sales Manager)",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_sales_manager",
			"description": "The Sales Manager who acts now: the one picked above, or their delegate while on leave",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_2_user",
			"label": "Level 2 Approver",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_level_1_user",
			"depends_on": "eval:doc.alt_level_2_user || doc.alt_level_2_approver",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_approval_column",
			"fieldtype": "Column Break",
			"insert_after": "alt_level_2_user",
		},
		{
			"fieldname": "alt_level_1_approver",
			"label": "Level 1 Approved By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_approval_column",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_1_approved_on",
			"label": "Level 1 Approved On",
			"fieldtype": "Datetime",
			"insert_after": "alt_level_1_approver",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_2_approver",
			"label": "Level 2 Approved By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "alt_level_1_approved_on",
			"depends_on": "eval:doc.alt_level_2_user || doc.alt_level_2_approver",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_2_approved_on",
			"label": "Level 2 Approved On",
			"fieldtype": "Datetime",
			"insert_after": "alt_level_2_approver",
			"depends_on": "eval:doc.alt_level_2_user || doc.alt_level_2_approver",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_1_remarks",
			"label": "Level 1 Approval Remarks",
			"fieldtype": "Small Text",
			"insert_after": "alt_level_2_approved_on",
			"depends_on": "eval:doc.alt_level_1_remarks",
			"description": "Changes the Sales Manager asked for when approving",
			**_APPROVAL_FIELD,
		},
		{
			"fieldname": "alt_level_2_remarks",
			"label": "Level 2 Approval Remarks",
			"fieldtype": "Small Text",
			"insert_after": "alt_level_1_remarks",
			"depends_on": "eval:doc.alt_level_2_remarks",
			"description": "Changes the Sales Director asked for when approving",
			**_APPROVAL_FIELD,
		},
	],
	"Opportunity": [
		{
			"fieldname": "alt_quotation",
			"label": "Quotation",
			"fieldtype": "Link",
			"options": "Quotation",
			"insert_after": "expected_closing",
			"read_only": 1,
			"no_copy": 1,
			"description": "The quotation of this Deal; the amount and the Sales Stage follow it",
		},
	],
	"Customer": [
		{
			"fieldname": "alt_customer_stage",
			"label": "Customer Stage",
			"fieldtype": "Select",
			"options": "Account\nCustomer",
			"default": "Account",
			"insert_after": "customer_type",
			"read_only": 1,
			"no_copy": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": "Account until the first submitted Sales Order, then Customer",
		},
		{
			"fieldname": TAX_TYPE_FIELD,
			"label": "Customer classification",
			"fieldtype": "Select",
			# no leading "\n": Frappe splits options on newlines, so it would show an empty choice
			"options": f"{TAX_LOCAL}\n{TAX_OVERSEAS}",
			"insert_after": "alt_customer_stage",
			"reqd": 1,
			"allow_in_quick_entry": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": (
				"Local: GSTIN is mandatory and the customer needs an address with that GSTIN, unless the "
				"GST Category (Tax tab) is Unregistered: then no GSTIN, billing address in India. "
				"Overseas: GST Category Overseas, no GSTIN."
			),
		},
		{
			"fieldname": "alt_udyam_id",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"label": "Udyam ID",
			"fieldtype": "Data",
			"insert_after": "gst_category",
			"depends_on": f"eval:doc.{TAX_TYPE_FIELD}=='{TAX_LOCAL}'",
			"description": "Udyam Registration Number (MSME), e.g. UDYAM-XX-00-0000000. Local customers only.",
		},
	],
	"Sales Order": [
		{
			"fieldname": "alt_lpo_attachment",
			"label": "LPO Attachment",
			"fieldtype": "Attach",
			"insert_after": "po_date",
			"allow_on_submit": 0,
			"description": "The client's LPO; LPO number, date and attachment are needed to confirm the order",
		},
	],
	"Selling Settings": [
		{
			"fieldname": "alt_quotation_approval_section",
			"label": "Quotation Approval",
			"fieldtype": "Section Break",
			"insert_after": "allow_zero_qty_in_sales_order",
		},
		{
			"fieldname": LEVEL_2_LIMIT_FIELD,
			"label": "Quotation Level 2 Approval Above",
			"fieldtype": "Currency",
			"insert_after": "alt_quotation_approval_section",
			"non_negative": 1,
			"description": (
				"Every quotation is approved by a Sales Manager. Quotations whose grand total "
				"(company currency) is above this amount also need a Quotation Level 2 Approver. "
				"Leave 0 for Sales Manager approval only."
			),
		},
	],
}

# state -> Workflow State style
STATE_STYLES = {
	DRAFT: "",
	PENDING_MANAGER: "Warning",
	PENDING_LEVEL_2: "Warning",
	PENDING_MD: "Warning",
	REJECTED: "Danger",
	APPROVED: "Primary",
	SENT_TO_CLIENT: "Info",
	CLIENT_APPROVED: "Success",
	REVISION_REQUESTED: "Warning",
	LOST: "Danger",
}

# Quotation approval steps are on the workflow (setup/approval_workflow.py). After Approved
# the client decision is recorded by the salesperson: (state, doc_status, role that can edit there).
CLIENT_STATES = [
	(SENT_TO_CLIENT, "1", SALES_USER),
	(CLIENT_APPROVED, "1", SALES_USER),
	(REVISION_REQUESTED, "2", SALES_USER),
	(LOST, "1", SALES_USER),
]

# (from state, action, to state, allowed role, allow self approval, condition)
CLIENT_TRANSITIONS = [
	(APPROVED, "Send to Client", SENT_TO_CLIENT, SALES_USER, 1, None),
	(SENT_TO_CLIENT, "Client Accepted", CLIENT_APPROVED, SALES_USER, 1, None),
	(SENT_TO_CLIENT, "Client Requested Revision", REVISION_REQUESTED, SALES_USER, 1, None),
	(SENT_TO_CLIENT, "Client Rejected", LOST, SALES_USER, 1, None),
]

# Approvers and their approval records: the approvals are logged as comments instead. The approver
# fields still hold the data (workflow conditions, the approver popups and the reports use them).
HIDDEN_APPROVAL_FIELDS = {
	"alt_approval_band",
	"alt_level_1_user", "alt_level_1_approver", "alt_level_1_approved_on", "alt_level_1_remarks",
	"alt_level_2_user", "alt_level_2_approver", "alt_level_2_approved_on", "alt_level_2_remarks",
	"alt_level_3_user", "alt_level_3_approver", "alt_level_3_approved_on", "alt_level_3_remarks",
}

# Level 3 (above 10,00,000 the Managing Director) and the band the document is in
LEVEL_3_FIELDS = [
	{
		"fieldname": "alt_approval_band",
		"label": "Approval Band",
		"fieldtype": "Int",
		"read_only": 1,
		"insert_after": "alt_approval_level",
		"description": "Band of the approval steps for the grand total (set on save; the workflow follows it)",
		**_APPROVAL_FIELD,
	},
	{
		"fieldname": "alt_level_3_user",
		"label": "Level 3 Approver (Managing Director)",
		"fieldtype": "Link",
		"options": "User",
		"insert_after": "alt_level_2_user",
		"depends_on": "eval:doc.alt_level_3_user || doc.alt_level_3_approver",
		**_APPROVAL_FIELD,
	},
	{
		"fieldname": "alt_level_3_approver",
		"label": "Level 3 Approved By",
		"fieldtype": "Link",
		"options": "User",
		"insert_after": "alt_level_2_remarks",
		"depends_on": "eval:doc.alt_level_3_user || doc.alt_level_3_approver",
		**_APPROVAL_FIELD,
	},
	{
		"fieldname": "alt_level_3_approved_on",
		"label": "Level 3 Approved On",
		"fieldtype": "Datetime",
		"insert_after": "alt_level_3_approver",
		"depends_on": "eval:doc.alt_level_3_user || doc.alt_level_3_approver",
		**_APPROVAL_FIELD,
	},
	{
		"fieldname": "alt_level_3_remarks",
		"label": "Level 3 Approval Remarks",
		"fieldtype": "Small Text",
		"insert_after": "alt_level_3_approved_on",
		"depends_on": "eval:doc.alt_level_3_remarks",
		"description": "Changes the Managing Director asked for when approving",
		**_APPROVAL_FIELD,
	},
]


# The approver picked for levels 2 and 3. alt_level_N_user holds who acts now: the picked approver, or
# the person they delegated to (Approval Delegation), so the approval can go back when that ends.
PICKED_FIELDS = [
	{
		"fieldname": f"alt_level_{level}_picked",
		"label": f"Level {level} Approver (Picked)",
		"fieldtype": "Link",
		"options": "User",
		"insert_after": f"alt_level_{level}_user",
		"hidden": 1,
		**_APPROVAL_FIELD,
	}
	for level in (2, 3)
]


def execute():
	if not frappe.db.exists("DocType", "Quotation"):
		return  # ERPNext not installed on this site

	quotation_fields = CUSTOM_FIELDS["Quotation"] + LEVEL_3_FIELDS + PICKED_FIELDS
	for field in quotation_fields:
		if field["fieldname"] in HIDDEN_APPROVAL_FIELDS:
			field["hidden"] = 1  # shown as comments on the timeline instead (sales/quotation.py)
	create_custom_fields({**CUSTOM_FIELDS, "Quotation": quotation_fields}, update=True)
	_hide_unused_fields()
	_lead_phone_fields()
	_set_customer_stages()
	_set_customer_tax_types()
	_customer_form_rules()
	_sales_role_permissions()
	_lead_form_rules()
	_create_sales_stages()
	_deal_stage_follows_quotation()
	_retire_prospect()
	_create_role()
	_create_workflow_states()
	_create_workflow_actions()
	_create_workflow()
	from alantech_erp.setup.approval_permissions import execute as approver_read_permissions

	approver_read_permissions()  # approvers can open the documents they approve
	frappe.db.commit()


def _create_role():
	"""Level 2 role; org_structure gives it to the ALT Sales Head and ALT Managing Director profiles."""
	if not frappe.db.exists("Role", LEVEL_2_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": LEVEL_2_ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def _create_workflow_states():
	for state, style in STATE_STYLES.items():
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state, "style": style}
			).insert(ignore_permissions=True)


def _create_workflow_actions():
	for action in dict.fromkeys(t[1] for t in CLIENT_TRANSITIONS):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc(
				{"doctype": "Workflow Action Master", "workflow_action_name": action}
			).insert(ignore_permissions=True)


def client_decision():
	"""What follows the approval steps in the Quotation workflow (setup/approval_workflow.py generate)."""
	return {
		"approved": ("0", SALES_USER),  # Approved stays a draft so the owner can apply the remarks
		"states": list(CLIENT_STATES),
		"transitions": [
			{"state": s, "action": a, "next_state": n, "allowed": r, "self_approval": sa, "condition": c}
			for s, a, n, r, sa, c in CLIENT_TRANSITIONS
		],
	}


def _create_workflow():
	"""Approval steps of the workflow (setup/approval_workflow.py), then the client decision."""
	from alantech_erp.setup.approval_workflow import sync_workflow

	is_new = not frappe.db.exists("Workflow", WORKFLOW_NAME)
	sync_workflow("Quotation")
	if is_new and frappe.db.exists("Workflow", WORKFLOW_NAME):
		# Inserting the workflow puts every existing submitted quotation in "Approved".
		# Move the ones already ordered or lost to the matching state.
		for status, state in (("Ordered", CLIENT_APPROVED), ("Partially Ordered", CLIENT_APPROVED), ("Lost", LOST)):
			frappe.db.set_value(
				"Quotation",
				{"docstatus": 1, "status": status},
				"workflow_state",
				state,
				update_modified=False,
			)


# Quotation fields Alantech did not use in Zoho CRM (requirements: coupon, incoterm, shipping rule, UTM...)
HIDDEN_QUOTATION_FIELDS = ("coupon_code", "incoterm", "named_place", "shipping_rule", "utm_medium", "utm_content")


def _hide_unused_fields():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	meta = frappe.get_meta("Quotation")
	for field in HIDDEN_QUOTATION_FIELDS:
		df = meta.get_field(field)
		if df and not df.hidden and not df.reqd:
			make_property_setter("Quotation", field, "hidden", 1, "Check", validate_fields_for_doctype=False)


def _lead_phone_fields():
	"""Lead Mobile No and WhatsApp: Phone fields with a country code picker, as the Employee's Mobile;
	the number is checked on save (sales/lead.py validate)."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for field in ("mobile_no", "whatsapp_no"):
		make_property_setter("Lead", field, "fieldtype", "Phone", "Select", validate_fields_for_doctype=False)
		make_property_setter("Lead", field, "options", "", "Text", validate_fields_for_doctype=False)


def _set_customer_stages():
	"""Customers with a submitted Sales Order are at stage Customer; the rest are Accounts."""
	if not frappe.db.has_column("Customer", "alt_customer_stage"):
		return
	ordered = frappe.get_all("Sales Order", filters={"docstatus": 1}, pluck="customer", distinct=True)
	if ordered:
		frappe.db.set_value(
			"Customer",
			{"name": ["in", ordered], "alt_customer_stage": ["!=", "Customer"]},
			"alt_customer_stage",
			"Customer",
			update_modified=False,
		)
	frappe.db.set_value(
		"Customer",
		{"alt_customer_stage": ["is", "not set"]},
		"alt_customer_stage",
		"Account",
		update_modified=False,
	)


# --------------------------------------------------------------------------- Deal sales stages
def _create_sales_stages():
	for stage in SALES_STAGES:
		if not frappe.db.exists("Sales Stage", stage):
			frappe.get_doc({"doctype": "Sales Stage", "stage_name": stage}).insert(ignore_permissions=True)


def _deal_stage_follows_quotation():
	"""Opportunity.sales_stage: Alantech default (not Prospecting), read only on a Deal from a
	quotation, and every such Deal moved to the stage of its quotation."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	from alantech_erp.sales.deal import keeps_stage, sales_stage_for

	meta = frappe.get_meta("Opportunity")
	if not meta.has_field("sales_stage"):
		return
	df = meta.get_field("sales_stage")
	from alantech_erp.setup.crm_field_help import HELP

	for prop, value, prop_type in (
		("default", STAGE_DRAFT, "Data"),
		("read_only_depends_on", "", "Code"),
		("description", HELP["Opportunity"]["sales_stage"], "Small Text"),
	):
		if (df.get(prop) or "") != value:
			make_property_setter("Opportunity", "sales_stage", prop, value, prop_type, validate_fields_for_doctype=False)

	if not meta.has_field("alt_quotation"):
		return
	deals = frappe.get_all(
		"Opportunity",
		filters={"alt_quotation": ["is", "set"], "status": ["!=", "Closed"]},
		fields=["name", "alt_quotation", "sales_stage", "status"],
	)
	for deal in deals:
		if not frappe.db.exists("Quotation", deal.alt_quotation):
			continue
		stage = sales_stage_for(frappe.get_doc("Quotation", deal.alt_quotation))
		if stage and stage != deal.sales_stage and not keeps_stage(stage, deal):
			from alantech_erp.sales.deal import status_for

			frappe.db.set_value(
				"Opportunity",
				deal.name,
				{"sales_stage": stage, "alt_deal_stage": stage, "status": status_for(stage, deal.alt_quotation) or deal.status},
				update_modified=False,
			)


# --------------------------------------------------------------------------- Prospect (not used)
def _retire_prospect():
	"""Hide the Prospect flow: Customer "From Prospect" hidden, Prospect left to System Managers.

	Prospect permissions become a single System Manager row (Custom DocPerm) the first time, so it
	drops out of the CRM menus and search for everyone else; Role Permissions Manager > Reset to
	Default brings the standard ones back.
	"""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	df = frappe.get_meta("Customer").get_field("prospect_name")
	if df and not df.hidden:
		make_property_setter("Customer", "prospect_name", "hidden", 1, "Check", validate_fields_for_doctype=False)

	if not frappe.db.exists("DocType", "Prospect") or frappe.db.exists("Custom DocPerm", {"parent": "Prospect"}):
		return
	frappe.get_doc(
		{
			"doctype": "Custom DocPerm",
			"parent": "Prospect",
			"parenttype": "DocType",
			"parentfield": "permissions",
			"role": "System Manager",
			"permlevel": 0,
			"read": 1,
			"write": 1,
			"delete": 1,
			"report": 1,
			"export": 1,
			"print": 1,
			"email": 1,
			"share": 1,
		}
	).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Prospect")


# --------------------------------------------------------------------------- Customer rules (CRM-F04)
_NOT_INDIVIDUAL = "eval:doc.customer_type!='Individual'"
_NEW = "eval:doc.__islocal"
# (field, property, value, property type): rules also checked server side (sales/customer*.py)
CUSTOMER_PROPERTIES = [
	# Loan Details tab (added by the lending app, with Is NPA under it): not used on this site
	("loan_details_tab", "hidden", "1", "Check"),
	# ERPNext hides the whole "Primary Address and Contact" section, and with it Mobile No / Email ID
	("primary_address_and_contact_detail", "hidden", "0", "Check"),
	# Mobile No / Email ID: entered on a new customer (the Primary Contact is made from them),
	# then shown from the Primary Contact as before
	# ERPNext hides both (read-only, fetched from the Primary Contact): unhidden here so a customer
	# made from a Lead, or a new one, shows and takes them
	("mobile_no", "hidden", "0", "Check"),
	# Quick entry: mandatory on a new customer, so it must show there too (a hidden required field blocked Save)
	("mobile_no", "allow_in_quick_entry", "1", "Check"),
	# Phone: Frappe checks the number format and the phone keypad; sales/customer_unique.py
	# also checks new and changed values (country code, one customer per number)
	("mobile_no", "fieldtype", "Phone", "Select"),
	("mobile_no", "options", "", "Text"),
	("mobile_no", "read_only_depends_on", "eval:!doc.__islocal", "Code"),
	("mobile_no", "mandatory_depends_on", _NEW, "Code"),
	("mobile_no", "description", "With country code, e.g. +91 98470 12345. Unique: one customer per mobile number.", "Small Text"),
	("email_id", "hidden", "0", "Check"),
	("email_id", "allow_in_quick_entry", "1", "Check"),
	("email_id", "fieldtype", "Data", "Select"),
	("email_id", "options", "", "Text"),
	("email_id", "read_only_depends_on", "eval:!doc.__islocal", "Code"),
	("email_id", "mandatory_depends_on", _NEW, "Code"),
	("email_id", "description", "Unique: one customer per email.", "Small Text"),
	# Company: Territory and Industry mandatory; Individual: no Industry
	("territory", "mandatory_depends_on", _NOT_INDIVIDUAL, "Code"),
	("territory", "allow_in_quick_entry", "1", "Check"),
	("industry", "mandatory_depends_on", _NOT_INDIVIDUAL, "Code"),
	("industry", "depends_on", _NOT_INDIVIDUAL, "Code"),
	("industry", "allow_in_quick_entry", "1", "Check"),
	# Overseas: Default Currency mandatory
	("default_currency", "mandatory_depends_on", "eval:doc.alt_tax_type=='Overseas'", "Code"),
	("default_currency", "depends_on", "eval:doc.alt_tax_type=='Overseas' || doc.default_currency", "Code"),
	("default_currency", "allow_in_quick_entry", "1", "Check"),
]


# Lead: Mobile No and Email ID are mandatory; Lead Source and Description (notes) too, as in Zoho
LEAD_PROPERTIES = [
	("mobile_no", "reqd", "1", "Check"),
	("email_id", "reqd", "1", "Check"),
	("source", "reqd", "1", "Check"),
	("notes", "reqd", "1", "Check"),
]


def _lead_form_rules():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	meta = frappe.get_meta("Lead")
	for field, prop, value, prop_type in LEAD_PROPERTIES:
		df = meta.get_field(field)
		if df and cstr(df.get(prop)) != value:
			make_property_setter("Lead", field, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Lead")


def _customer_form_rules():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	from alantech_erp.sales.customer_unique import setup_keys

	meta = frappe.get_meta("Customer")
	for field, prop, value, prop_type in CUSTOMER_PROPERTIES:
		df = meta.get_field(field)
		if df and cstr(df.get(prop)) != value:
			make_property_setter("Customer", field, prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Customer")
	setup_keys()


# Role rights the sales flow relies on (Custom DocPerm rows, set once and kept after that)
#   Customer: a Sales Manager changes locked fields and moves contact values (sales/customer.py,
#             sales/customer_unique.py), which needs write. Standard ERPNext gives read only.
#   Sales Order: Sales User (Sales Engineers) do not cancel or amend a confirmed order; a Sales
#             Manager still does. Standard ERPNext lets Sales User cancel and amend.
#   Technical Offer: Sales Engineers create and edit the offer behind a quotation (Sales User is
#             read only in the doctype JSON). Submitting it stays as it is.
#   Item: sales users pick items on quotations and orders, so they need read (live site showed
#             "No permission for Item" for Sales Engineers). Read only.
SALES_ROLE_PERMISSIONS = [
	("Customer", "Sales Manager", {"write": 1}),
	("Sales Order", "Sales User", {"cancel": 0, "amend": 0}),
	("Technical Offer", "Sales User", {"create": 1, "write": 1}),
	("Item", "Sales User", {"read": 1, "select": 1}),
	("Item", "Sales Manager", {"read": 1, "select": 1}),
	("Item", "Sales Engineer", {"read": 1, "select": 1}),
]


def _sales_role_permissions():
	from frappe.permissions import add_permission, update_permission_property

	for doctype, role, rights in SALES_ROLE_PERMISSIONS:
		if not frappe.db.exists("DocType", doctype) or not frappe.db.exists("Role", role):
			continue
		if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0}):
			add_permission(doctype, role, 0)
		for ptype, value in rights.items():
			current = frappe.db.get_value(
				"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0}, ptype
			)
			if cint(current) != value:
				update_permission_property(doctype, role, 0, ptype, value)


# --------------------------------------------------------------------------- Customer tax type
def _set_customer_tax_types():
	"""Existing customers without a Tax Type: Overseas from GST Category, Local from a GSTIN."""
	from alantech_erp.sales.customer import tax_type_from_gst

	if not frappe.db.has_column("Customer", TAX_TYPE_FIELD) or not frappe.db.has_column("Customer", "gst_category"):
		return
	for row in frappe.get_all(
		"Customer",
		filters={TAX_TYPE_FIELD: ["is", "not set"]},
		fields=["name", "gst_category", "gstin"],
	):
		tax_type = tax_type_from_gst(row.gst_category, row.gstin)
		if tax_type:
			frappe.db.set_value("Customer", row.name, TAX_TYPE_FIELD, tax_type, update_modified=False)
