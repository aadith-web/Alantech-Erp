# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: "Qualified" is the final stage of a Deal, after Client Accepted: its Sales Order is submitted.

  Sales Stage, CRM Settings > Deal Stages (100%, Closed, Converted) and the Kanban boards by Deal Stage
  Deals with a submitted Sales Order       -> Qualified
  Deals in Qualified without one (the earlier version put open Deals without a quotation there)
                                           -> their quotation's stage, else Quotation Draft
"""

import frappe

from alantech_erp.sales import STAGE_ACCEPTED, STAGE_DRAFT, STAGE_LOST, STAGE_QUALIFIED
from alantech_erp.sales.deal import STAGE_SELECT_FIELD, order_of_deal, sales_stage_for
from alantech_erp.sales.forecast import (
	CATEGORY_FIELD,
	CLOSED,
	CRM_SETTINGS,
	CRM_STAGES_FIELD,
	STAGE_PROBABILITY_FIELD,
)

FIRST_PROBABILITY = 5  # what the earlier version gave a new Deal in Qualified
DRAFT_PROBABILITY = 10


def execute():
	if not frappe.db.exists("DocType", "Opportunity"):
		return
	if not frappe.db.exists("Sales Stage", STAGE_QUALIFIED):
		frappe.get_doc({"doctype": "Sales Stage", "stage_name": STAGE_QUALIFIED}).insert(ignore_permissions=True)
	if frappe.get_meta("Sales Stage").has_field(CATEGORY_FIELD):
		frappe.db.set_value(
			"Sales Stage", STAGE_QUALIFIED, {CATEGORY_FIELD: CLOSED, STAGE_PROBABILITY_FIELD: 100}, update_modified=False
		)
	_settings_row()
	_kanban_column()
	_move_deals()


def _place(rows, new, stage_of):
	"""rows with `new` after Client Accepted (else before Lost, else last), numbered again."""
	names = [stage_of(r) for r in rows]
	if STAGE_ACCEPTED in names:
		at = names.index(STAGE_ACCEPTED) + 1
	else:
		at = names.index(STAGE_LOST) if STAGE_LOST in names else len(rows)
	rows.insert(at, new)
	for idx, row in enumerate(rows, start=1):
		row.idx = idx
	return rows


def _settings_row():
	if not frappe.db.exists("DocType", CRM_SETTINGS) or not frappe.get_meta(CRM_SETTINGS).has_field(CRM_STAGES_FIELD):
		return
	crm = frappe.get_single(CRM_SETTINGS)
	if not crm.get(CRM_STAGES_FIELD):
		return  # setup/sales_performance.py fills it with every stage
	row = next((r for r in crm.get(CRM_STAGES_FIELD) if r.sales_stage == STAGE_QUALIFIED), None) or crm.append(
		CRM_STAGES_FIELD, {"sales_stage": STAGE_QUALIFIED}
	)
	row.update({"forecast_category": CLOSED, "probability": 100, "deal_status": "Converted"})
	others = [r for r in crm.get(CRM_STAGES_FIELD) if r is not row]
	crm.set(CRM_STAGES_FIELD, _place(others, row, lambda r: r.sales_stage))
	crm.flags.ignore_mandatory = True
	crm.save(ignore_permissions=True)


def _kanban_column():
	for name in frappe.get_all(
		"Kanban Board", filters={"reference_doctype": "Opportunity", "field_name": STAGE_SELECT_FIELD}, pluck="name"
	):
		board = frappe.get_doc("Kanban Board", name)
		column = next((c for c in board.columns if c.column_name == STAGE_QUALIFIED), None) or board.append(
			"columns", {"column_name": STAGE_QUALIFIED, "status": "Active"}
		)
		others = [c for c in board.columns if c is not column]
		board.set("columns", _place(others, column, lambda c: c.column_name))
		board.flags.ignore_validate = True
		board.save(ignore_permissions=True)


def _move_deals():
	meta = frappe.get_meta("Opportunity")
	if not meta.has_field("sales_stage"):
		return
	ordered = _deals_with_order()

	back = 0
	for deal in frappe.get_all(
		"Opportunity", filters={"sales_stage": STAGE_QUALIFIED}, fields=["name", "status", "probability", "alt_quotation"]
	):
		if deal.name in ordered:
			continue
		stage = None
		if deal.alt_quotation and frappe.db.exists("Quotation", deal.alt_quotation):
			stage = sales_stage_for(frappe.get_doc("Quotation", deal.alt_quotation))
		values = _stage(meta, stage or STAGE_DRAFT)
		if not stage and deal.probability == FIRST_PROBABILITY:
			values["probability"] = DRAFT_PROBABILITY
		frappe.db.set_value("Opportunity", deal.name, values, update_modified=False)
		back += 1

	qualified = 0
	for deal in ordered:
		row = frappe.db.get_value("Opportunity", deal, ["sales_stage", "status"], as_dict=True)
		if not row or row.status in ("Lost", "Closed"):
			continue
		if row.sales_stage != STAGE_QUALIFIED or row.status != "Converted":
			frappe.db.set_value(
				"Opportunity", deal, {**_stage(meta, STAGE_QUALIFIED), "status": "Converted"}, update_modified=False
			)
			qualified += 1
	print(f"Deals moved back from {STAGE_QUALIFIED}: {back}; Deals with a Sales Order moved to {STAGE_QUALIFIED}: {qualified}")


def _stage(meta, stage):
	values = {"sales_stage": stage}
	if meta.has_field(STAGE_SELECT_FIELD):
		values[STAGE_SELECT_FIELD] = stage
	return values


def _deals_with_order():
	quotations = frappe.get_all(
		"Sales Order Item",
		filters={"docstatus": 1, "parenttype": "Sales Order", "prevdoc_docname": ["is", "set"]},
		pluck="prevdoc_docname",
		distinct=True,
	)
	deals = set()
	if quotations:
		deals.update(
			frappe.get_all(
				"Quotation", filters={"name": ["in", quotations], "docstatus": 1, "opportunity": ["is", "set"]}, pluck="opportunity"
			)
		)
	if frappe.get_meta("Sales Order").has_field("opportunity"):
		deals.update(
			frappe.get_all("Sales Order", filters={"docstatus": 1, "opportunity": ["is", "set"]}, pluck="opportunity")
		)
	return {d for d in deals if order_of_deal(d)}
