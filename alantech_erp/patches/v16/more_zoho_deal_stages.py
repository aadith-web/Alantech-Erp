# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: the other three Zoho CRM Deal stages (sales/__init__.py): Identify Decision Makers, Closed-Lost to
Competition and Cancelled. The Sales Stages, their rows in CRM Settings > Deal Stages and Kanban columns.

Deals imported from Zoho in one of them go back to it: the import had put them in Qualification / Closed Lost.
Only those still there and without a quotation; the bundled zoho_import/deals.xlsx says which they are.
"""

import os

import frappe

from alantech_erp.sales import LOST_STAGES, STAGE_CANCELLED, STAGE_COMPETITION, STAGE_DECISION, STAGE_DRAFT, STAGE_LOST
from alantech_erp.sales.deal import STAGE_SELECT_FIELD
from alantech_erp.sales.forecast import CATEGORY_FIELD, CRM_SETTINGS, CRM_STAGES_FIELD, STAGE_PROBABILITY_FIELD
from alantech_erp.setup.sales_performance import STAGE_DEFAULTS

# new stage -> where the import had put its Deals
NEW = {STAGE_DECISION: STAGE_DRAFT, STAGE_COMPETITION: STAGE_LOST, STAGE_CANCELLED: STAGE_LOST}


def execute():
	if not frappe.db.exists("DocType", "Opportunity"):
		return
	_sales_stages()
	_crm_settings()
	_kanban()
	moved = _imported_deals()
	frappe.clear_cache(doctype="Opportunity")
	print("Zoho deals put back in their stage:", ", ".join(f"{stage} {n}" for stage, n in moved.items()))


def _sales_stages():
	has_defaults = frappe.get_meta("Sales Stage").has_field(CATEGORY_FIELD)
	for stage in NEW:
		if frappe.db.exists("Sales Stage", stage):
			continue
		frappe.get_doc({"doctype": "Sales Stage", "stage_name": stage}).insert(ignore_permissions=True)
		if has_defaults:
			category, probability = STAGE_DEFAULTS[stage]
			frappe.db.set_value("Sales Stage", stage, {CATEGORY_FIELD: category, STAGE_PROBABILITY_FIELD: probability})


def _crm_settings():
	if not frappe.db.exists("DocType", CRM_SETTINGS) or not frappe.get_meta(CRM_SETTINGS).has_field(CRM_STAGES_FIELD):
		return
	crm = frappe.get_single(CRM_SETTINGS)
	present = {r.sales_stage for r in crm.get(CRM_STAGES_FIELD)}
	if not present or not set(NEW) - present:
		return  # an empty table is filled with every stage after the migrate (setup/sales_performance.py)
	for stage in NEW:
		if stage not in present:
			category, probability = STAGE_DEFAULTS[stage]
			crm.append(CRM_STAGES_FIELD, {
				"sales_stage": stage, "forecast_category": category, "probability": probability,
				"deal_status": "Lost" if stage in LOST_STAGES else "Open",
			})
	order = list(STAGE_DEFAULTS)
	rows = sorted(crm.get(CRM_STAGES_FIELD), key=lambda r: order.index(r.sales_stage) if r.sales_stage in order else len(order))
	for idx, row in enumerate(rows, start=1):
		row.idx = idx
	crm.set(CRM_STAGES_FIELD, rows)
	crm.flags.ignore_mandatory = True
	crm.save(ignore_permissions=True)


def _kanban():
	for name in frappe.get_all(
		"Kanban Board",
		filters={"reference_doctype": "Opportunity", "field_name": ["in", [STAGE_SELECT_FIELD, "sales_stage"]]},
		pluck="name",
	):
		board = frappe.get_doc("Kanban Board", name)
		present = {c.column_name for c in board.columns}
		for stage in NEW:
			if stage not in present:
				board.append("columns", {"column_name": stage})
		board.flags.ignore_validate = True
		board.save(ignore_permissions=True)


def _imported_deals():
	moved = dict.fromkeys(NEW, 0)
	path = frappe.get_app_path("alantech_erp", "zoho_import", "deals.xlsx")
	if not os.path.exists(path):
		return moved
	from alantech_erp.sales.zoho_import import _record_id, _site_note_ids, clean, read_rows

	meta = frappe.get_meta("Opportunity")
	filters = {"sales_stage": ["in", list(set(NEW.values()))]}
	if meta.has_field("alt_quotation"):
		filters["alt_quotation"] = ["is", "not set"]
	now = dict(frappe.get_all("Opportunity", filters=filters, fields=["name", "sales_stage"], as_list=True))
	if not now:
		return moved
	on_site = _site_note_ids("Opportunity")
	for row in read_rows(path):
		stage, deal = clean(row.get("Stage")), on_site.get(_record_id(row))
		if stage not in NEW or now.get(deal) != NEW[stage]:
			continue
		values = {"sales_stage": stage}
		if meta.has_field(STAGE_SELECT_FIELD):
			values[STAGE_SELECT_FIELD] = stage
		if stage == STAGE_DECISION:
			values["probability"] = STAGE_DEFAULTS[stage][1]
		frappe.db.set_value("Opportunity", deal, values, update_modified=False)
		moved[stage] += 1
	return moved
