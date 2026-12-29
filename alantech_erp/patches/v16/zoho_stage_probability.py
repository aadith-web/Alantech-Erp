# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: CRM Settings > Deal Stages and the Sales Stages get Zoho CRM's Stage-Probability Mapping (STAGE_DEFAULTS in
setup/sales_performance.py), and Deals follow: the probability and forecast category of a Deal that still has the
ones its stage gave it, not of one set by hand. Won (Closed) Deals stay. Revised required becomes Lost."""

import frappe
from frappe.utils import flt

from alantech_erp.sales import STAGE_REVISION
from alantech_erp.sales.forecast import (
	CATEGORY_FIELD, CLOSED, CRM_SETTINGS, CRM_STAGES_FIELD, OMITTED, STAGE_PROBABILITY_FIELD, stage_defaults,
)
from alantech_erp.setup.sales_performance import LOST_STATUS_STAGES, STAGE_DEFAULTS


def execute():
	if not frappe.db.exists("DocType", "Opportunity") or not frappe.get_meta("Opportunity").has_field(CATEGORY_FIELD):
		return
	before = {stage: stage_defaults(stage) for stage in STAGE_DEFAULTS}
	_crm_settings()
	changed = 0
	for stage, (category, probability) in STAGE_DEFAULTS.items():
		if frappe.db.exists("Sales Stage", stage):
			frappe.db.set_value("Sales Stage", stage, {CATEGORY_FIELD: category, STAGE_PROBABILITY_FIELD: probability}, update_modified=False)
		for deal in frappe.get_all("Opportunity", filters={"sales_stage": stage, "status": ["not in", ["Converted", "Closed"]]},
			fields=["name", "status", "probability", CATEGORY_FIELD]):
			if deal.get(CATEGORY_FIELD) == CLOSED:
				continue
			values = {}
			if stage == STAGE_REVISION:
				values = {"status": "Lost", CATEGORY_FIELD: OMITTED, "probability": 0}
			elif deal.status == "Lost":
				# a lost Deal stays Omitted; 0 % in a lost stage
				values = {"probability": 0} if category == OMITTED else {}
			else:
				old_category, old_probability = before[stage]
				if deal.get(CATEGORY_FIELD) in (None, "", old_category):
					values[CATEGORY_FIELD] = category
				if flt(deal.probability) == flt(old_probability):
					values["probability"] = probability
			values = {k: v for k, v in values.items() if deal.get(k) != v}
			if values:
				frappe.db.set_value("Opportunity", deal.name, values, update_modified=False)
				changed += 1
	print(f"Zoho stage probabilities set; deals updated: {changed}")


def _crm_settings():
	if not frappe.db.exists("DocType", CRM_SETTINGS) or not frappe.get_meta(CRM_SETTINGS).has_field(CRM_STAGES_FIELD):
		return
	crm = frappe.get_single(CRM_SETTINGS)
	rows = crm.get(CRM_STAGES_FIELD)
	if not rows:
		return  # filled after the migrate (setup/sales_performance.py)
	for row in rows:
		if row.sales_stage in STAGE_DEFAULTS:
			row.forecast_category, row.probability = STAGE_DEFAULTS[row.sales_stage]
			row.deal_status = "Lost" if row.sales_stage in LOST_STATUS_STAGES else "Open"
	order = list(STAGE_DEFAULTS)
	rows = sorted(rows, key=lambda r: order.index(r.sales_stage) if r.sales_stage in order else len(order))
	for idx, row in enumerate(rows, start=1):
		row.idx = idx
	crm.set(CRM_STAGES_FIELD, rows)
	crm.flags.ignore_mandatory = True
	crm.save(ignore_permissions=True)
