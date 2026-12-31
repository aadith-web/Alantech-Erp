"""Deal (ERPNext Opportunity): its stage and amount follow its Quotation. make_deal: one from a Quotation (no button).
The usual way is Customer > Deal > Estimation > Quotation (sales/deal_flow.py).

The Deal is optional. It is filled from the quotation (customer, contact, quotation link) with
amount = quote value, expected closing date and owner entered in the dialog, the probability % of its stage.
A revised quotation updates the amount (sales/quotation.py sync_deal). Closing it as Won comes
with the Sales Order; Lost is the standard "Declare Lost" (reasons and competitors).

Sales Stage: set from the quotation (sales_stage_for) and moved along with it as the quotation goes
through approval, the client and revisions. The names are Zoho CRM's (sales/__init__.py). The user can also pick a stage on the Deal (click the stage path).
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_link_to_form, getdate, nowdate

from alantech_erp.sales import (
	DRAFT,
	LOST,
	LOST_AS_FIELD,
	LOST_STAGES,
	SALES_STAGES,
	STAGE_BY_STATE,
	STAGE_COMPETITION,
	STAGE_DECISION,
	STAGE_DRAFT,
	STAGE_LOST,
	STAGE_REVISION,
	STAGE_SENT,
	STAGE_WON,
	workflow_is_active,
)


def sales_stage_for(quotation):
	"""Deal Sales Stage for the quotation's current state (None: leave the Deal as it is)."""
	if cint(quotation.docstatus) == 1 and quotation_has_order(quotation.name):
		return STAGE_WON
	state = quotation.get("workflow_state") if workflow_is_active() else None
	if state:
		if state == DRAFT and quotation.get("amended_from"):
			return STAGE_REVISION  # the client asked for a revision and this is the new version
		return lost_stage_of(quotation) if state == LOST else STAGE_BY_STATE.get(state)
	# no approval workflow on the site: by docstatus
	if cint(quotation.docstatus) == 0:
		return STAGE_REVISION if quotation.get("amended_from") else STAGE_DRAFT
	if cint(quotation.docstatus) == 1:
		return lost_stage_of(quotation) if quotation.get("status") == "Lost" else STAGE_SENT
	return None


def lost_stage_of(quotation):
	"""Which of the lost stages: picked at Client Rejected; else Set as Lost with a competitor is the competition."""
	picked = quotation.get(LOST_AS_FIELD)
	if picked in LOST_STAGES:
		return picked
	return STAGE_COMPETITION if quotation.get("competitors") else STAGE_LOST


def keeps_stage(stage, deal):
	"""The Deal (its sales_stage, status) stays as it is although its quotation says `stage`:
	- Identify Decision Makers, picked by hand while the quotation is still a draft
	- a more exact lost stage picked by hand than the quotation's plain Closed Lost
	- a Deal that was lost or cancelled on the Deal itself"""
	if stage == STAGE_DRAFT and deal.sales_stage == STAGE_DECISION:
		return True
	if stage == STAGE_LOST and deal.sales_stage in LOST_STAGES:
		return True
	return deal.status == "Lost" and stage not in LOST_STAGES and not awaits_revision(deal)


def awaits_revision(deal):
	"""Revised required counts as lost (Zoho CRM's mapping) only until the revised quotation moves on: the Deal
	then opens again. Not one that was Set as Lost on the Deal itself, which has a Lost Reason."""
	return deal.sales_stage == STAGE_REVISION and not (
		deal.get("name") and frappe.db.exists("Opportunity Lost Reason Detail", {"parenttype": "Opportunity", "parent": deal.name})
	)


class RevisionStatus:
	"""Opportunity (extend_doctype_class): "Revised required" may be picked while the quotation is still active.

	Its status Lost is only Zoho CRM's mapping until the revised quotation moves on, so ERPNext's "Cannot declare as
	Lost because an active Quotation exists" is not for it. An ordered quotation still refuses it."""

	def validate_status_against_quotations(self, quotation_status):
		if self.status == "Lost" and self.sales_stage == STAGE_REVISION and quotation_status == "Quotation":
			return
		super().validate_status_against_quotations(quotation_status)

	def map_fields(self):
		"""As ERPNext (empty fields from the party), read at once instead of two queries for each empty field."""
		if not self.opportunity_from or not self.party_name:
			return
		party = {df.fieldname for df in frappe.get_meta(self.opportunity_from).fields if not df.get("is_custom_field")}
		party &= set(frappe.get_meta(self.opportunity_from).get_valid_columns())
		empty = [field for field in self.meta.get_valid_columns() if not self.get(field) and field in party]
		if empty:
			self.update(frappe.db.get_value(self.opportunity_from, self.party_name, empty, as_dict=True) or {})


WON_STATUS = "Converted"  # the Sales Order is submitted (ERPNext sets it too)


def status_for(stage, quotation=None):
	"""Deal Status for a stage set from its quotation."""
	from alantech_erp.sales.forecast import stage_status

	return WON_STATUS if stage == STAGE_WON and quotation and quotation_has_order(quotation) else stage_status(stage)


def quotation_has_order(quotation):
	return bool(
		frappe.db.exists("Sales Order Item", {"prevdoc_docname": quotation, "docstatus": 1, "parenttype": "Sales Order"})
	)


def order_of_deal(deal):
	"""A submitted Sales Order of the Deal: made from one of its quotations, or linked to the Deal itself."""
	quotations = frappe.get_all("Quotation", filters={"opportunity": deal, "docstatus": 1}, pluck="name")
	if quotations:
		order = frappe.db.get_value(
			"Sales Order Item",
			{"prevdoc_docname": ["in", quotations], "docstatus": 1, "parenttype": "Sales Order"},
			"parent",
		)
		if order:
			return order
	if frappe.get_meta("Sales Order").has_field("opportunity"):
		return frappe.db.get_value("Sales Order", {"opportunity": deal, "docstatus": 1}, "name")
	return None


def stage_exists(stage):
	return bool(stage) and stage in SALES_STAGES and frappe.db.exists("Sales Stage", stage)


STAGE_SELECT_FIELD = "alt_deal_stage"  # Select copy of sales_stage for the Kanban board (setup/sales_performance.py)


def validate_opportunity(doc, method=None):
	"""Opportunity validate: no Prospect flow (Deals are for Customers)."""
	if doc.meta.has_field(STAGE_SELECT_FIELD):
		doc.set(STAGE_SELECT_FIELD, doc.get("sales_stage") or None)
	if doc.get("sales_stage") and (doc.is_new() or doc.has_value_changed("sales_stage")):
		# the Deal's status follows its stage (CRM Settings > Deal Stages)
		from alantech_erp.sales.forecast import stage_status

		if doc.sales_stage == STAGE_WON and not doc.is_new() and order_of_deal(doc.name):
			doc.status = WON_STATUS
		else:
			doc.status = stage_status(doc.sales_stage) or doc.status
	if doc.get("opportunity_from") == "Prospect":
		frappe.throw(
			_("Prospects are not used. Convert the Lead to a Customer and create the Deal from the Customer."),
			title=_("Prospect Not Used"),
		)


@frappe.whitelist(methods=["POST"])
def make_deal(quotation, pipeline=None, probability=None, expected_closing=None, opportunity_owner=None):
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	frappe.has_permission("Opportunity", "create", throw=True)

	if doc.docstatus == 2:
		frappe.throw(_("Quotation {0} is cancelled.").format(frappe.bold(doc.name)))
	if doc.opportunity:
		frappe.throw(
			_("Quotation {0} already has Deal {1}.").format(
				frappe.bold(doc.name), get_link_to_form("Opportunity", doc.opportunity)
			),
			title=_("Deal Exists"),
		)
	if doc.quotation_to != "Customer":
		frappe.throw(
			_("Convert Lead {0} to a Customer before creating the Deal.").format(frappe.bold(doc.party_name)),
			title=_("Customer Required"),
		)
	pipeline_field = frappe.get_meta("Opportunity").get_field("alt_pipeline")
	pipelines = [p for p in ((pipeline_field and pipeline_field.options) or "").split("\n") if p]
	if pipeline and pipeline not in pipelines:
		frappe.throw(_("Pipeline {0} is not one of: {1}.").format(frappe.bold(pipeline), ", ".join(pipelines)))
	typed = probability not in (None, "")  # not in the dialog any more: the Sales Stage sets it (read only on the Deal)
	probability = flt(probability)
	if probability < 0 or probability > 100:
		frappe.throw(_("Probability must be between 0 and 100%."))
	if expected_closing and getdate(expected_closing) < getdate(nowdate()):
		frappe.throw(_("The expected closing date cannot be in the past."))

	deal = frappe.new_doc("Opportunity")
	deal.update(
		{
			"opportunity_from": "Customer",
			"party_name": doc.party_name,
			"customer_name": doc.customer_name,
			"contact_person": doc.contact_person,
			"contact_email": doc.get("contact_email"),
			"contact_mobile": doc.get("contact_mobile"),
			"company": doc.company,
			"currency": doc.currency,
			"conversion_rate": doc.conversion_rate or 1,
			"transaction_date": nowdate(),
			"opportunity_amount": doc.grand_total,
			"base_opportunity_amount": doc.base_grand_total,
			"probability": probability,
			"expected_closing": expected_closing or doc.valid_till,
			"opportunity_owner": opportunity_owner or doc.owner,
			"territory": doc.get("territory"),
			"customer_group": doc.get("customer_group"),
			"alt_quotation": doc.name,
			"alt_pipeline": pipeline or None,
		}
	)
	stage = sales_stage_for(doc)
	if stage_exists(stage):
		deal.sales_stage = stage
	for field in ("utm_source", "utm_medium", "utm_campaign", "utm_content"):
		if deal.meta.has_field(field) and doc.get(field):
			deal.set(field, doc.get(field))
	if cint(doc.docstatus) == 1 and deal.meta.get_field("status") and "Quotation" in (
		deal.meta.get_field("status").options or ""
	).split("\n"):
		deal.status = "Quotation"
	deal.flags.keep_probability = typed  # given by the caller; the stage's default must not replace it
	deal.insert()

	doc.db_set("opportunity", deal.name)
	if doc.get("alt_estimation") and not frappe.db.get_value("Estimation", doc.alt_estimation, "opportunity"):
		frappe.db.set_value("Estimation", doc.alt_estimation, "opportunity", deal.name)
	doc.add_comment("Info", _("Deal {0} created").format(get_link_to_form("Opportunity", deal.name)))
	return deal.name
