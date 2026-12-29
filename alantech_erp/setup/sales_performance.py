"""Sales forecast and commission setup (sales/forecast.py, sales/commission.py).

* Opportunity (Deal): Forecast Category and Sales Person.
* Sales Stage: the Forecast Category and Probability a Deal gets on reaching it, seeded for the
  Alantech stages (sales/__init__.py) without touching values already changed by hand.
* Existing Deals get their Sales Person (from the Deal owner) and category (from stage / status).
* Sales Performance Settings defaults.

Runs on every `bench migrate` (after_migrate in hooks.py); safe to re-run.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from alantech_erp.sales import (
	SALES_STAGES,
	LOST_STAGES,
	STAGE_CANCELLED,
	STAGE_COMPETITION,
	STAGE_DECISION,
	STAGE_DRAFT,
	STAGE_LOST,
	STAGE_PROPOSAL,
	STAGE_REVISION,
	STAGE_SENT,
	STAGE_WON,
)
from alantech_erp.sales.deal import STAGE_SELECT_FIELD
from alantech_erp.sales.forecast import (
	CATEGORIES,
	CATEGORY_FIELD,
	CLOSED,
	COMMIT,
	OMITTED,
	PIPELINE,
	SALES_PERSON_FIELD,
	CRM_STAGES_FIELD,
	SETTINGS,
	STAGE_PROBABILITY_FIELD,
	WON_AMOUNT_FIELD,
	WON_BY_FIELD,
	WON_DATE_FIELD,
	category_for_status,
)

CUSTOM_FIELDS = {
	"Opportunity": [
		{
			"fieldname": CATEGORY_FIELD,
			"label": "Forecast Category",
			"fieldtype": "Select",
			# leading blank: a new Deal starts empty and the Sales Stage decides (validate)
			"options": "\n" + "\n".join(CATEGORIES),
			"default": "",
			"insert_after": "probability",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "Set from the Sales Stage when it moves; change it to override (Commit = will close this period)",
		},
		{
			"fieldname": STAGE_SELECT_FIELD,
			"label": "Deal Stage",
			"fieldtype": "Select",
			# a copy of the Sales Stage as a Select, so the Deal Kanban board can group by it
			"options": "\n" + "\n".join(SALES_STAGES),
			"insert_after": "sales_stage",
			"read_only": 1,
			"no_copy": 1,
			"description": "Copy of the Sales Stage (for the Kanban board)",
		},
		{
			"fieldname": SALES_PERSON_FIELD,
			"label": "Sales Person",
			"fieldtype": "Link",
			"options": "Sales Person",
			"insert_after": "opportunity_owner",
			"in_standard_filter": 1,
			"search_index": 1,
			"read_only": 1,
			"description": "From the Deal owner's employee; the forecast rolls up the Sales Person tree from here",
		},
		{
			"fieldname": WON_DATE_FIELD,
			"label": "Won Date",
			"fieldtype": "Date",
			"insert_after": CATEGORY_FIELD,
			"read_only": 1,
			"no_copy": 1,
			"in_standard_filter": 1,
			"depends_on": f"eval:doc.{WON_DATE_FIELD}",
			"description": "The Sales Order date, or the day it was closed by hand",
		},
		{
			"fieldname": WON_AMOUNT_FIELD,
			"label": "Won Amount (Company Currency)",
			"fieldtype": "Currency",
			"options": "Company:company:default_currency",
			"insert_after": WON_DATE_FIELD,
			"read_only": 1,
			"no_copy": 1,
			"depends_on": f"eval:doc.{WON_DATE_FIELD}",
		},
		{
			"fieldname": WON_BY_FIELD,
			"label": "Won By Sales Order",
			"fieldtype": "Link",
			"options": "Sales Order",
			"insert_after": WON_AMOUNT_FIELD,
			"read_only": 1,
			"no_copy": 1,
			"depends_on": f"eval:doc.{WON_BY_FIELD}",
		},
	],
	"Sales Stage": [
		{
			"fieldname": CATEGORY_FIELD,
			"label": "Forecast Category",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(CATEGORIES),
			"insert_after": "stage_name",
			"in_list_view": 1,
		},
		{
			"fieldname": STAGE_PROBABILITY_FIELD,
			"label": "Default Probability (%)",
			"fieldtype": "Percent",
			"insert_after": CATEGORY_FIELD,
			"in_list_view": 1,
			"description": "Used when CRM Settings has no Deal Stage row for this stage (set the probability there)",
		},
	],
	# Deal stages and their probability, set in CRM Settings (sales/forecast.py stage_settings)
	"CRM Settings": [
		{
			"fieldname": "alt_deal_stage_section",
			"fieldtype": "Section Break",
			"label": "Deal Stages & Probability",
			"insert_after": "column_break_jbzj",
		},
		{
			"fieldname": CRM_STAGES_FIELD,
			"label": "Deal Stages",
			"fieldtype": "Table",
			"options": "Deal Stage Setting",
			"insert_after": "alt_deal_stage_section",
			"description": "Forecast category and probability a Deal gets when it reaches each Sales Stage",
		},
	],
}

# Alantech stages: (forecast category, probability %)
STAGE_DEFAULTS = {
	# Zoho CRM's Stage-Probability Mapping, in its order
	STAGE_DRAFT: (PIPELINE, 10),
	STAGE_REVISION: (OMITTED, 0),
	STAGE_CANCELLED: (OMITTED, 0),
	STAGE_DECISION: (PIPELINE, 60),
	STAGE_PROPOSAL: (PIPELINE, 75),
	STAGE_SENT: (PIPELINE, 90),
	STAGE_WON: (COMMIT, 100),  # Closed with the Sales Order, which also credits the commission (sales/forecast.py)
	STAGE_LOST: (OMITTED, 0),
	STAGE_COMPETITION: (OMITTED, 0),
}
# Zoho's record category Closed Lost: the Deal's Status in these stages is Lost
LOST_STATUS_STAGES = (STAGE_REVISION, *LOST_STAGES)


def execute():
	if not frappe.db.exists("DocType", "Opportunity"):
		return  # ERPNext not installed
	create_custom_fields(CUSTOM_FIELDS, update=True)
	_seed_stages()
	_seed_crm_stages()
	_backfill_deal_status()
	_backfill_stage_select()
	_backfill_deals()
	_settings_defaults()
	frappe.db.commit()


def _seed_stages():
	for stage, (category, probability) in STAGE_DEFAULTS.items():
		if not frappe.db.exists("Sales Stage", stage):
			continue
		current = frappe.db.get_value(
			"Sales Stage", stage, [CATEGORY_FIELD, STAGE_PROBABILITY_FIELD], as_dict=True
		)
		if not current.get(CATEGORY_FIELD):  # never overwrite a category set by hand
			frappe.db.set_value(
				"Sales Stage",
				stage,
				{CATEGORY_FIELD: category, STAGE_PROBABILITY_FIELD: probability},
				update_modified=False,
			)


def _backfill_stage_select():
	"""Deal Stage (Select) follows the Sales Stage for every Deal."""
	frappe.db.sql(
		"""update `tabOpportunity` set `{0}` = `sales_stage`
		where ifnull(`{0}`, '') != ifnull(`sales_stage`, '')""".format(STAGE_SELECT_FIELD)
	)


def _backfill_deal_status():
	"""CRM Settings Deal Status for rows made before it existed, and Deals whose status does not match their stage."""
	if not frappe.db.exists("DocType", "CRM Settings") or not frappe.get_meta("CRM Settings").has_field(
		CRM_STAGES_FIELD
	):
		return
	for row in frappe.get_all(
		"Deal Stage Setting",
		filters={"parent": "CRM Settings", "parentfield": CRM_STAGES_FIELD},
		fields=["name", "sales_stage", "deal_status"],
	):
		if not row.deal_status:
			frappe.db.set_value("Deal Stage Setting", row.name, "deal_status", "Lost" if row.sales_stage in LOST_STATUS_STAGES else "Open", update_modified=False)
	revision = frappe.db.get_value(
		"Deal Stage Setting",
		{"parent": "CRM Settings", "parentfield": CRM_STAGES_FIELD, "sales_stage": STAGE_REVISION},
		"deal_status",
	)
	lost = LOST_STAGES if revision == "Open" else LOST_STATUS_STAGES
	# a Deal in a stage whose status is Lost is Lost; one in any other stage is Open (not Converted / Closed by hand)
	frappe.db.sql(
		"""update `tabOpportunity` set `status` = 'Lost'
		where `sales_stage` in %s and `status` = 'Open'""",
		(lost,),
	)
	frappe.db.sql(
		"""update `tabOpportunity` set `status` = 'Open'
		where `sales_stage` not in %s and `status` = 'Lost' and ifnull(`lost_on`, '') = ''""",
		(lost,),
	)


def _seed_crm_stages():
	"""CRM Settings > Deal Stages: one row per Alantech stage, only while the table is empty."""
	if not frappe.db.exists("DocType", "CRM Settings") or not frappe.get_meta("CRM Settings").has_field(
		CRM_STAGES_FIELD
	):
		return
	crm = frappe.get_single("CRM Settings")
	if crm.get(CRM_STAGES_FIELD):
		return
	for stage, (category, probability) in STAGE_DEFAULTS.items():
		if not frappe.db.exists("Sales Stage", stage):
			continue
		crm.append(
			CRM_STAGES_FIELD,
			{
				"sales_stage": stage,
				"forecast_category": category,
				"probability": probability,
				"deal_status": "Lost" if stage in LOST_STATUS_STAGES else "Open",
			},
		)
	if crm.get(CRM_STAGES_FIELD):
		crm.flags.ignore_mandatory = True
		crm.save(ignore_permissions=True)


def _backfill_deals():
	"""Sales Person / category for Deals made before this feature; Won Date for Deals already won."""
	from alantech_erp.sales.hierarchy import sales_person_of_user

	deals = frappe.get_all(
		"Opportunity",
		or_filters={
			SALES_PERSON_FIELD: ["is", "not set"],
			CATEGORY_FIELD: ["is", "not set"],
			"status": "Converted",
		},
		fields=[
			"name",
			"opportunity_owner",
			"owner",
			"sales_stage",
			"status",
			"modified",
			"base_opportunity_amount",
			SALES_PERSON_FIELD,
			CATEGORY_FIELD,
			WON_DATE_FIELD,
		],
	)
	categories = dict(frappe.get_all("Sales Stage", fields=["name", CATEGORY_FIELD], as_list=True))
	for deal in deals:
		values = {}
		if not deal.get(SALES_PERSON_FIELD):
			person = sales_person_of_user(deal.opportunity_owner or deal.owner)
			if person:
				values[SALES_PERSON_FIELD] = person.name
		if not deal.get(CATEGORY_FIELD):
			values[CATEGORY_FIELD] = (
				category_for_status(deal.status) or categories.get(deal.sales_stage) or PIPELINE
			)
		if (values.get(CATEGORY_FIELD) or deal.get(CATEGORY_FIELD)) == CLOSED and not deal.get(
			WON_DATE_FIELD
		):
			# won before this feature: dated on its last change, at the Deal amount
			values[WON_DATE_FIELD] = frappe.utils.getdate(deal.modified)
			values[WON_AMOUNT_FIELD] = deal.base_opportunity_amount
		if values:
			frappe.db.set_value("Opportunity", deal.name, values, update_modified=False)


def _settings_defaults():
	if not frappe.db.exists("DocType", SETTINGS):
		return
	doc = frappe.get_single(SETTINGS)
	if doc.won_source:
		return  # already set up
	doc.won_source = "Sales Order"
	doc.period_type = "Month"
	doc.enable_commission = 1
	doc.default_basis = "Sales Invoice"
	doc.payout_method = "Journal Entry"
	doc.flags.ignore_permissions = True
	doc.flags.ignore_mandatory = True
	doc.save()
