"""Sales flow (Alantech CRM workflow deck, requirements of 29-Oct-2026):

Lead -> Customer (Company = Zoho Account, Individual = Zoho Contact) -> Estimation (optional,
prepared by the Sales Manager) -> Technical Offer -> Quotation -> approval -> client -> Sales Order
(with the client's LPO). The Deal is made from the Customer, before or after the Quotation (sales/deal_flow.py).

Internal approval, value based and routed up the sales hierarchy (sales/hierarchy.py):
  Level 1: the creator's own Sales Manager (Sales Person tree) approves every quotation before it
           goes to the client. Nobody in the tree above the creator: any Sales Manager.
  Level 2: quotations above the limit in Selling Settings ("Quotation Level 2 Approval Above",
           company currency, grand total) also need the Sales Director above the creator
           (role "Quotation Level 2 Approver"). With no limit set, Level 1 is final.
  Either level can reject with remarks; the salesperson corrects and resubmits (back to Level 1).
  Approve opens a remarks popup (optional): the changes the salesperson must make before sending.

Approved (still a draft): only the quotation's owner can edit it, to apply the approver's remarks;
items, prices, discounts and taxes stay as approved (a price change needs Reject / Resubmit).
Send to Client submits it: from then on nothing can be edited.

Client decision: the salesperson records Client Accepted / Requested Revision / Rejected.
A revision cancels the Quotation; the amended version goes back through the same chain and keeps
the same Estimation (and Deal, whose amount follows the revised quotation).
"""

WORKFLOW_NAME = "ALT Quotation Approval"

# Roles
SALES_USER = "Sales User"
SALES_MANAGER = "Sales Manager"
LEVEL_2_ROLE = "Quotation Level 2 Approver"

# Approval levels (Quotation.alt_approval_level)
LEVEL_1 = "Level 1"
LEVEL_2 = "Level 2"
LEVEL_3 = "Level 3"

# Selling Settings field holding the Level 2 limit
LEVEL_2_LIMIT_FIELD = "alt_quotation_level_2_limit"

# Workflow states
DRAFT = "Draft"
PENDING_MANAGER = "Pending Manager Approval"
PENDING_LEVEL_2 = "Pending Level 2 Approval"
PENDING_FINANCE = "Pending Finance Approval"  # Accounts Manager (above 10,00,000 and Purchase Order)
PENDING_MD = "Pending Managing Director Approval"
# every state that waits for an approver (the workflow's Approval Steps; sales/approval_routing.py)
PENDING_STATES = (PENDING_MANAGER, PENDING_LEVEL_2, PENDING_FINANCE, PENDING_MD)
REJECTED = "Rejected"
APPROVED = "Approved"
SENT_TO_CLIENT = "Sent to Client"
CLIENT_APPROVED = "Client Approved"
REVISION_REQUESTED = "Revision Requested"
LOST = "Lost"

# States in which the quoted prices are fixed (Approved: editable by the owner except the prices)
LOCKED_STATES = (APPROVED, SENT_TO_CLIENT, CLIENT_APPROVED)

# Client decision that asks how the quotation was lost, and the Quotation field that keeps it (one of LOST_STAGES)
CLIENT_REJECTED_ACTION = "Client Rejected"
LOST_AS_FIELD = "alt_lost_as"
# Workflow action that needs remarks
REJECT_ACTION = "Reject"
# Workflow action with optional approval remarks (Level 1 and Level 2)
APPROVE_ACTION = "Approve"
# Workflow > All Levels Approved By (Role): straight to Approved from any pending step
APPROVE_ALL_ACTION = "Approve All Levels"
# Quotation fields holding the approval remarks of each level
APPROVAL_REMARKS_FIELDS = {
    LEVEL_1: "alt_level_1_remarks",
    LEVEL_2: "alt_level_2_remarks",
    LEVEL_3: "alt_level_3_remarks",
}

# --------------------------------------------------------------------------- Deal sales stages
# The Deal (Opportunity) is only made from a Quotation, so its Sales Stage follows the quotation
# (sales/deal.py sales_stage_for, kept current by sales/quotation.py sync_deal). The ERPNext
# pre-quote stages (Prospecting, Needs Analysis...) are not offered on the Deal.
# The names are Zoho CRM's.
STAGE_DRAFT = "Qualification"  # the quotation is a draft
STAGE_REVISION = "Revised required"  # the client asked for a revision
STAGE_DECISION = "Identify Decision Makers"  # picked by hand on the Deal while its quotation is a draft
STAGE_PROPOSAL = "Proposal/Price Quote"  # in approval, or approved and not sent yet
STAGE_SENT = "Negotiation/Review"  # sent to the client
STAGE_WON = "Closed Won"  # the client accepted; the Deal's Status is Converted once the Sales Order is submitted
STAGE_LOST = "Closed Lost"
STAGE_COMPETITION = "Closed-Lost to Competition"  # Client Rejected: lost to a competitor
STAGE_CANCELLED = "Cancelled"  # Client Rejected: the client cancelled the requirement
# the Deal is over without an order (Status Lost, not in the forecast nor in the funnel)
LOST_STAGES = (STAGE_LOST, STAGE_COMPETITION, STAGE_CANCELLED)

# in pipeline order (Opportunity form offers only these)
SALES_STAGES = (
	STAGE_DRAFT,
	STAGE_REVISION,
	STAGE_DECISION,
	STAGE_PROPOSAL,
	STAGE_SENT,
	STAGE_WON,
	*LOST_STAGES,
)
# The dashboard funnel, in the order of Zoho CRM's "Deals by Stages" (api/sales_dashboard.py _funnel)
FUNNEL_STAGES = (
	STAGE_DRAFT,
	STAGE_REVISION,
	STAGE_CANCELLED,
	STAGE_DECISION,
	STAGE_PROPOSAL,
	STAGE_SENT,
	STAGE_WON,
	STAGE_LOST,
	STAGE_COMPETITION,
)

# quotation workflow state -> Deal sales stage (a draft amended from a revision: STAGE_REVISION)
STAGE_BY_STATE = {
	DRAFT: STAGE_DRAFT,
	REJECTED: STAGE_DRAFT,
	PENDING_MANAGER: STAGE_PROPOSAL,
	PENDING_LEVEL_2: STAGE_PROPOSAL,
	PENDING_FINANCE: STAGE_PROPOSAL,
	PENDING_MD: STAGE_PROPOSAL,
	APPROVED: STAGE_PROPOSAL,
	SENT_TO_CLIENT: STAGE_SENT,
	REVISION_REQUESTED: STAGE_REVISION,
	CLIENT_APPROVED: STAGE_WON,
	LOST: STAGE_LOST,  # or another of LOST_STAGES, as picked at Client Rejected (sales/deal.py lost_stage_of)
}

# --------------------------------------------------------------------------- Customer tax type
# Local: GSTIN mandatory, and an Address carrying that GSTIN (sales/customer.py).
# Overseas: GST Category "Overseas", no GSTIN.
TAX_TYPE_FIELD = "alt_tax_type"
TAX_LOCAL = "Local"
TAX_OVERSEAS = "Overseas"


def workflow_is_active():
	from frappe.model.workflow import get_workflow_name

	return get_workflow_name("Quotation") == WORKFLOW_NAME

# --------------------------------------------------------------------------- Customer rules (CRM-F04)
# Customer Type: Company (Zoho Account) or Individual (Zoho Contact).
INDIVIDUAL = "Individual"
# Mobile No and Email ID mandatory and unique across customers; GSTIN unique (sales/customer_unique.py).
# Cleaned-up copies of the customer's mobile and email, unique in the database.
MOBILE_KEY_FIELD = "alt_mobile_key"
EMAIL_KEY_FIELD = "alt_email_key"
# Customer Type, Tax Type and GSTIN are fixed after the first submitted transaction, except for:
LOCKED_FIELD_EDITORS = (SALES_MANAGER, "System Manager")
