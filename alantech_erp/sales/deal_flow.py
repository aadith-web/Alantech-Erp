# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer -> Deal -> Estimation -> Quotation, each made from the one before it and linked to it.

One at a time: what is there already is worked on, so its Create button is hidden and it is under View instead.

  Customer: Create > Deal          when no Deal of the customer is running or won
  Deal: Create > Estimation        when it has no active quotation and no estimation that can still be quoted
  Deal: Create > Quotation         when it has no active quotation; made from the Deal's submitted Estimation, if any

They show again when the Deal / the quotation is lost or cancelled. A quotation on a lost Deal opens that Deal again.
A Deal that was ordered or closed by hand takes no new documents.
What is made for the customer without going through the Deal is linked to it by itself, in either order: a quotation or
estimation to the running Deal, a new Deal to the quotation or estimation that is there already.

Forms: public/js/customer.js, public/js/opportunity.js and estimation.js.
"""

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import get_link_to_form, nowdate

from alantech_erp.sales import LOST, LOST_STAGES, REVISION_REQUESTED, STAGE_REVISION

DONE = ("Converted", "Closed")


def deal_is_over(deal) -> bool:
	"""Lost, cancelled or closed. Revised required is Lost for Zoho's mapping only: the revision is awaited."""
	if deal.sales_stage in LOST_STAGES or deal.status == "Closed":
		return True
	return deal.status == "Lost" and deal.sales_stage != STAGE_REVISION


def running_deal(customer):
	"""The newest Deal of the customer that is not lost, cancelled or closed (a won one counts)."""
	deals = frappe.get_all(
		"Opportunity",
		filters={"opportunity_from": "Customer", "party_name": customer},
		fields=["name", "status", "sales_stage"],
		order_by="creation desc",
	)
	return next((deal.name for deal in deals if not deal_is_over(deal)), None)


def newer_deal(deal):
	"""The running Deal of the same customer, when this one is lost: work goes on there, this one stays closed."""
	row = frappe.db.get_value("Opportunity", deal, ["status", "sales_stage", "party_name"], as_dict=True)
	return running_deal(row.party_name) if deal_is_over(row) else None


def quotation_is_active(row) -> bool:
	"""Not lost and not cancelled; a cancelled one that waits for its revision still is."""
	if row.docstatus == 2:
		return row.workflow_state == REVISION_REQUESTED and not frappe.db.exists("Quotation", {"amended_from": row.name})
	return row.status != "Lost" and row.workflow_state != LOST


def _quotations(filters):
	fields = ["name", "docstatus", "status", "alt_estimation"]
	if frappe.get_meta("Quotation").has_field("workflow_state"):
		fields.append("workflow_state")
	return frappe.get_all("Quotation", filters=filters, fields=fields, order_by="creation desc")


def active_quotation(deal):
	return next((row.name for row in _quotations({"opportunity": deal}) if quotation_is_active(row)), None)


def open_estimation(deal):
	"""The Deal's newest Estimation that is not quoted yet: a draft, or submitted. One whose quotations are all lost
	or cancelled was refused: it is not in the way of a new one."""
	for est in frappe.get_all(
		"Estimation",
		filters={"opportunity": deal, "docstatus": ["<", 2]},
		fields=["name", "docstatus"],
		order_by="creation desc",
	):
		if not _quotations({"alt_estimation": est.name}):
			return est
	return None


@frappe.whitelist()
def customer_state(customer: str) -> dict:
	frappe.has_permission("Customer", "read", customer, throw=True)
	deal = running_deal(customer)
	return {
		"can_create": not deal,
		"deal": deal,
		"can_open": bool(deal and frappe.has_permission("Opportunity", "read", deal)),
	}


@frappe.whitelist()
def deal_state(deal: str) -> dict:
	frappe.has_permission("Opportunity", "read", deal, throw=True)
	status, party_type = frappe.db.get_value("Opportunity", deal, ["status", "opportunity_from"])
	quotation = active_quotation(deal)
	est = open_estimation(deal)
	free = status not in DONE and party_type == "Customer" and not quotation and not newer_deal(deal)
	return {
		"can_quote": free,
		"can_estimate": free and not est,
		"quotation": quotation,
		"estimation": est and est.name,
		"estimation_draft": bool(est and est.docstatus == 0),
	}


def check_can_quote(deal):
	status, party_type = frappe.db.get_value("Opportunity", deal, ["status", "opportunity_from"])
	if party_type != "Customer":
		frappe.throw(_("Convert the Lead of this Deal to a Customer first."), title=_("Customer Required"))
	if status in DONE:
		frappe.throw(_("Deal {0} is {1}.").format(get_link_to_form("Opportunity", deal), _(status)), title=_("Deal Finished"))
	quotation = active_quotation(deal)
	if quotation:
		frappe.throw(
			_("Deal {0} already has Quotation {1}. A new one can be made when it is lost or cancelled.").format(
				frappe.bold(deal), get_link_to_form("Quotation", quotation)
			),
			title=_("Quotation Exists"),
		)
	other = newer_deal(deal)
	if other:
		frappe.throw(
			_("Deal {0} is lost and its customer has Deal {1} now. Continue there.").format(
				frappe.bold(deal), get_link_to_form("Opportunity", other)
			),
			title=_("Deal Finished"),
		)


# --------------------------------------------------------------------------- Create
@frappe.whitelist()
def make_deal(source_name: str, target_doc=None):
	"""Customer: Create > Deal"""
	from erpnext.selling.doctype.customer.customer import make_opportunity

	deal = running_deal(source_name)
	if deal:
		frappe.throw(
			_("Customer {0} already has Deal {1}. A new one can be made when it is lost or cancelled.").format(
				frappe.bold(source_name), get_link_to_form("Opportunity", deal)
			),
			title=_("Deal Exists"),
		)
	doc = make_opportunity(source_name, target_doc)
	customer = frappe.get_cached_doc("Customer", source_name)
	doc.opportunity_from = "Customer"
	doc.party_name = source_name
	doc.customer_name = customer.customer_name
	doc.transaction_date = nowdate()
	doc.opportunity_owner = frappe.session.user
	doc.company = doc.company or frappe.defaults.get_user_default("Company")
	doc.currency = customer.default_currency or doc.currency
	if customer.get("lead_name"):
		doc.utm_source = doc.get("utm_source") or frappe.db.get_value("Lead", customer.lead_name, "utm_source")
	return doc


@frappe.whitelist()
def make_estimation(source_name: str, target_doc=None):
	"""Deal: Create > Estimation"""
	check_can_quote(source_name)
	est = open_estimation(source_name)
	if est:
		frappe.throw(
			_("Deal {0} already has Estimation {1}.").format(frappe.bold(source_name), get_link_to_form("Estimation", est.name)),
			title=_("Estimation Exists"),
		)

	def set_missing_values(source, target):
		target.customer = source.party_name
		target.opportunity = source.name
		target.sales_user = source.opportunity_owner
		target.estimation_date = nowdate()

	return get_mapped_doc(
		"Opportunity",
		source_name,
		{
			"Opportunity": {
				"doctype": "Estimation",
				"field_no_map": ["naming_series", "items", "status", "remarks", "title", "amended_from"],
			}
		},
		target_doc,
		set_missing_values,
	)


@frappe.whitelist()
def make_quotation(source_name: str, target_doc=None):
	"""Deal: Create > Quotation, with the items and prices of its newest Estimation when there is one."""
	check_can_quote(source_name)
	est = open_estimation(source_name)
	if est and est.docstatus == 0:
		frappe.throw(
			_("Estimation {0} of this Deal is still a draft. Submit it first: the quotation takes its items and prices from it.").format(
				get_link_to_form("Estimation", est.name)
			),
			title=_("Estimation Not Submitted"),
		)
	# after a lost quotation: the same estimation again, unless there is a new one
	source = est.name if est else frappe.db.get_value(
		"Estimation", {"opportunity": source_name, "docstatus": 1}, "name", order_by="creation desc"
	)
	if source:
		from alantech_erp.alantech.doctype.estimation.estimation import make_quotation as from_estimation

		return from_estimation(source, target_doc)

	from erpnext.crm.doctype.opportunity.opportunity import make_quotation as from_opportunity

	doc = from_opportunity(source_name, target_doc)
	doc.opportunity = source_name
	doc.transaction_date = nowdate()
	for table in ("lost_reasons", "competitors"):  # why the last quotation was lost
		doc.set(table, [])
	doc.order_lost_reason = None
	return doc


# --------------------------------------------------------------------------- links
def _free_deal(customer, but=None):
	"""The customer's running Deal, when its next quotation belongs to it: not ordered, no active quotation.
	Returns (deal, None), or (None, message) when it is taken."""
	deal = running_deal(customer) if customer else None
	if not deal or frappe.db.get_value("Opportunity", deal, "status") in DONE:
		return None, None
	taken = next(
		(row.name for row in _quotations({"opportunity": deal}) if row.name != but and quotation_is_active(row)), None
	)
	if taken:
		return None, _("Deal {0} of this customer already has Quotation {1}: this one is not linked to it.").format(
			get_link_to_form("Opportunity", deal), get_link_to_form("Quotation", taken)
		)
	return deal, None


def link_quotation(doc):
	"""Quotation validate: a quotation made for the customer (not from the Deal) goes to its running Deal, which then
	takes its amount, stage and later changes (sales/quotation.py sync_deal)."""
	if doc.docstatus != 0:
		return
	if doc.opportunity and frappe.db.get_value("Opportunity", doc.opportunity, "party_name") != doc.party_name:
		doc.opportunity = None  # the customer was changed
	if doc.opportunity or doc.get("quotation_to") != "Customer":
		return
	deal, taken = _free_deal(doc.party_name, doc.name)
	if deal:
		doc.opportunity = deal
		frappe.msgprint(_("Linked to Deal {0}").format(deal), alert=True, indicator="green")
	elif taken and doc.is_new():
		frappe.msgprint(taken, title=_("Deal Has a Quotation"), indicator="orange")
	if doc.opportunity and doc.get("alt_estimation"):
		if not frappe.db.get_value("Estimation", doc.alt_estimation, "opportunity"):
			frappe.db.set_value("Estimation", doc.alt_estimation, "opportunity", doc.opportunity)


def check_estimation_deal(doc):
	"""Estimation validate: its Deal is one of its Customer; one made for the customer goes to its running Deal."""
	if doc.docstatus != 0 or not doc.customer:
		return
	if doc.get("opportunity"):
		if frappe.db.get_value("Opportunity", doc.opportunity, "party_name") != doc.customer:
			frappe.throw(
				_("Deal {0} is not for Customer {1}.").format(
					get_link_to_form("Opportunity", doc.opportunity), frappe.bold(doc.customer)
				),
				title=_("Wrong Deal"),
			)
		return
	deal, _taken = _free_deal(doc.customer)
	est = open_estimation(deal) if deal else None
	if deal and (not est or est.name == doc.name):
		doc.opportunity = deal


def deal_before_insert(doc, method=None):
	"""A Deal made after the quotation: the customer's one active quotation that has no Deal yet belongs to it."""
	if doc.get("opportunity_from") != "Customer" or not doc.party_name or doc.get("alt_quotation"):
		return
	rows = [
		row for row in _quotations({"quotation_to": "Customer", "party_name": doc.party_name, "opportunity": ["is", "not set"]})
		if quotation_is_active(row) and row.status not in ("Ordered", "Partially Ordered", "Expired")
	]
	if len(rows) > 1:
		frappe.msgprint(
			_("This customer has {0} quotations without a Deal: {1}. Open and save the one that belongs to this Deal; it is then linked.").format(
				len(rows), ", ".join(get_link_to_form("Quotation", row.name) for row in rows[:5])
			),
			title=_("Quotations Without a Deal"),
			indicator="orange",
		)
	if len(rows) != 1:
		return
	from alantech_erp.sales.deal import sales_stage_for, stage_exists

	quotation = frappe.get_doc("Quotation", rows[0].name)
	doc.alt_quotation = quotation.name
	doc.update({
		"currency": quotation.currency, "conversion_rate": quotation.conversion_rate,
		"opportunity_amount": quotation.grand_total, "base_opportunity_amount": quotation.base_grand_total,
	})
	stage = sales_stage_for(quotation)
	if stage_exists(stage):
		doc.sales_stage = stage
	doc.flags.adopts = True


def deal_after_insert(doc, method=None):
	if doc.flags.adopts:
		frappe.db.set_value("Quotation", doc.alt_quotation, "opportunity", doc.name)
		estimation = frappe.db.get_value("Quotation", doc.alt_quotation, "alt_estimation")
		if estimation and not frappe.db.get_value("Estimation", estimation, "opportunity"):
			frappe.db.set_value("Estimation", estimation, "opportunity", doc.name)
	elif doc.get("opportunity_from") == "Customer" and not doc.get("alt_quotation"):
		# its estimation, made before the Deal
		filters = {"customer": doc.party_name, "opportunity": ["is", "not set"], "docstatus": ["<", 2]}
		names = [n for n in frappe.get_all("Estimation", filters=filters, pluck="name") if not _quotations({"alt_estimation": n})]
		if len(names) == 1:
			frappe.db.set_value("Estimation", names[0], "opportunity", doc.name)


def reopens(quotation, deal) -> bool:
	"""A new quotation (not a revision) was just made on a lost Deal."""
	flags = quotation.get("flags") or getattr(quotation, "flags", None) or {}
	return bool(
		flags.get("in_insert") and quotation.docstatus == 0 and not quotation.get("amended_from") and deal_is_over(deal)
	)


def clear_lost(deal, quotation):
	"""The Deal is open again: why it was lost stays as a comment, and on the lost quotation."""
	rows = {"parenttype": "Opportunity", "parent": deal}
	reasons = frappe.get_all("Opportunity Lost Reason Detail", filters=rows, pluck="lost_reason")
	detail = frappe.db.get_value("Opportunity", deal, "order_lost_reason")
	text = _("Opened again by Quotation {0}.").format(get_link_to_form("Quotation", quotation))
	why = [frappe.utils.escape_html(r) for r in [*reasons, detail] if r]
	if why:
		text += " " + _("It was lost before: {0}").format(", ".join(why))
	frappe.get_doc("Opportunity", deal).add_comment("Info", text)
	frappe.db.delete("Opportunity Lost Reason Detail", rows)
	frappe.db.set_value("Opportunity", deal, "order_lost_reason", None, update_modified=False)


def is_old_quotation(quotation, deal) -> bool:
	"""A lost or cancelled quotation that is saved again must not move a Deal that has a newer, active one."""
	if not deal.alt_quotation or deal.alt_quotation == quotation.name:
		return False
	if quotation.docstatus != 2 and quotation.get("workflow_state") != LOST and quotation.get("status") != "Lost":
		return False
	current = _quotations({"name": deal.alt_quotation, "opportunity": deal.name})
	return bool(current and quotation_is_active(current[0]))
