# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: ERPNext's own Sales Stages that Zoho CRM does not have (Prospecting, Needs Analysis...) go.

Their Deals move to the Zoho stage below, with CRM Settings > Deal Stages, Kanban boards and saved filters. A
stage somebody added is left alone."""

import frappe

from alantech_erp.patches.v16 import zoho_deal_stages as zoho
from alantech_erp.sales import STAGE_DECISION, STAGE_DRAFT
from alantech_erp.sales.deal import STAGE_SELECT_FIELD
from alantech_erp.sales.forecast import CRM_SETTINGS, CRM_STAGES_FIELD

MERGED = {
	"Prospecting": STAGE_DRAFT,
	"Needs Analysis": STAGE_DRAFT,
	"Value Proposition": STAGE_DRAFT,
	"Perception Analysis": STAGE_DRAFT,
	"Identifying Decision Makers": STAGE_DECISION,
}


def execute():
	old = {o: n for o, n in MERGED.items() if frappe.db.exists("Sales Stage", o) and frappe.db.exists("Sales Stage", n)}
	if not old:
		return
	moved = frappe.db.count("Opportunity", {"sales_stage": ["in", list(old)]})
	_crm_settings(old)  # first: its rows link the old stages
	for stage, new in old.items():
		if frappe.get_meta("Opportunity").has_field(STAGE_SELECT_FIELD):
			frappe.db.set_value("Opportunity", {"sales_stage": stage}, STAGE_SELECT_FIELD, new, update_modified=False)
		frappe.rename_doc("Sales Stage", stage, new, force=True, merge=True, show_alert=False)  # every link follows
	renamed, zoho.RENAMED = zoho.RENAMED, old
	try:
		zoho._kanban()
		zoho._saved_filters()
	finally:
		zoho.RENAMED = renamed
	frappe.clear_cache(doctype="Opportunity")
	print(f"Sales Stages removed: {', '.join(old)}; deals moved: {moved}")


def _crm_settings(old):
	if not frappe.db.exists("DocType", CRM_SETTINGS) or not frappe.get_meta(CRM_SETTINGS).has_field(CRM_STAGES_FIELD):
		return
	crm = frappe.get_single(CRM_SETTINGS)
	rows = [r for r in crm.get(CRM_STAGES_FIELD) if r.sales_stage not in old]
	if len(rows) == len(crm.get(CRM_STAGES_FIELD)):
		return
	for idx, row in enumerate(rows, start=1):
		row.idx = idx
	crm.set(CRM_STAGES_FIELD, rows)
	crm.flags.ignore_mandatory = True
	crm.save(ignore_permissions=True)
