# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: the Deal's Sales Stages get Zoho CRM's names (sales/__init__.py).

  Quotation Draft                         -> Qualification
  Quotation Revision                      -> Revised required
  Quotation Approval, Quotation Approved  -> Proposal/Price Quote
  Quotation Sent                          -> Negotiation/Review
  Client Accepted, Qualified              -> Closed Won
  Lost                                    -> Closed Lost

On Deals, every other link to a Sales Stage, CRM Settings > Deal Stages, Kanban boards, saved filters and
cards. Amount, probability, category and Status of the Deals stay as they are, but for:

  Deals with a submitted Sales Order: Closed Won, Status Converted
  Deals in Qualified without one (an earlier version put Deals without a quotation there): the stage of
    their quotation, else Qualification
  Deals imported from Zoho in Proposal/Price Quote: the import had put them in Quotation Sent together with
    Negotiation/Review; the bundled zoho_import/deals.xlsx says which they were
"""

import os

import frappe

from alantech_erp.sales import STAGE_DRAFT, STAGE_LOST, STAGE_PROPOSAL, STAGE_REVISION, STAGE_SENT, STAGE_WON
from alantech_erp.sales.deal import STAGE_SELECT_FIELD, WON_STATUS, order_of_deal, sales_stage_for
from alantech_erp.sales.forecast import CATEGORY_FIELD, CRM_SETTINGS, CRM_STAGES_FIELD, STAGE_PROBABILITY_FIELD

OLD_QUALIFIED = "Qualified"
RENAMED = {
	"Quotation Draft": STAGE_DRAFT,
	"Quotation Revision": STAGE_REVISION,
	"Quotation Approval": STAGE_PROPOSAL,
	"Quotation Approved": STAGE_PROPOSAL,
	"Quotation Sent": STAGE_SENT,
	"Client Accepted": STAGE_WON,
	OLD_QUALIFIED: STAGE_WON,
	"Lost": STAGE_LOST,
}
# of two stages that become one, the one whose category, probability and status are kept
KEPT = {STAGE_PROPOSAL: "Quotation Approved", STAGE_WON: "Client Accepted"}


def execute():
	if not frappe.db.exists("DocType", "Opportunity") or not frappe.db.exists("Sales Stage", {"name": ["in", list(RENAMED)]}):
		return
	proposals = _zoho_proposals()  # read while the old names are there
	qualified = frappe.get_all("Opportunity", filters={"sales_stage": OLD_QUALIFIED}, pluck="name")
	_sales_stages()
	_crm_settings()
	_links()
	_kanban()
	_saved_filters()
	_qualified_deals(qualified)
	for name in proposals:
		_set_stage(name, STAGE_PROPOSAL)
	ordered = _ordered_deals()
	_delete_old_stages()
	frappe.clear_cache(doctype="Opportunity")
	counts = frappe.get_all("Opportunity", fields=["sales_stage", {"COUNT": "name", "as": "n"}], group_by="sales_stage")
	print("Deal stages renamed:", ", ".join(f"{c.sales_stage or 'No stage'} {c.n}" for c in counts))
	print(f"Zoho deals put back in {STAGE_PROPOSAL}: {len(proposals)}; deals with a Sales Order set to {WON_STATUS}: {ordered}")


def _sources(new):
	"""Old names of a new stage, the one to keep the settings of first."""
	old = [o for o, n in RENAMED.items() if n == new]
	return sorted(old, key=lambda o: o != KEPT.get(new))


def _sales_stages():
	fields = [f for f in (CATEGORY_FIELD, STAGE_PROBABILITY_FIELD) if frappe.get_meta("Sales Stage").has_field(f)]
	for new in dict.fromkeys(RENAMED.values()):
		if not frappe.db.exists("Sales Stage", new):
			frappe.get_doc({"doctype": "Sales Stage", "stage_name": new}).insert(ignore_permissions=True)
		source = next((o for o in _sources(new) if frappe.db.exists("Sales Stage", o)), None)
		if source and fields:
			values = frappe.db.get_value("Sales Stage", source, fields, as_dict=True)
			frappe.db.set_value("Sales Stage", new, values, update_modified=False)


def _crm_settings():
	if not frappe.db.exists("DocType", CRM_SETTINGS) or not frappe.get_meta(CRM_SETTINGS).has_field(CRM_STAGES_FIELD):
		return
	crm = frappe.get_single(CRM_SETTINGS)
	rows = crm.get(CRM_STAGES_FIELD)
	if not any(r.sales_stage in RENAMED for r in rows):
		return
	present = {r.sales_stage for r in rows}
	kept, seen = [], set()
	for row in rows:
		new = RENAMED.get(row.sales_stage, row.sales_stage)
		source = next((o for o in _sources(new) if o in present), row.sales_stage)
		if new in seen or row.sales_stage != source:
			continue
		seen.add(new)
		row.sales_stage = new
		kept.append(row)
	for idx, row in enumerate(kept, start=1):
		row.idx = idx
	crm.set(CRM_STAGES_FIELD, kept)
	crm.flags.ignore_mandatory = True
	crm.save(ignore_permissions=True)


def _links():
	from frappe.model.rename_doc import get_link_fields

	targets = {(f["parent"], f["fieldname"]) for f in get_link_fields("Sales Stage") if not f["issingle"]}
	if frappe.get_meta("Opportunity").has_field(STAGE_SELECT_FIELD):
		targets.add(("Opportunity", STAGE_SELECT_FIELD))
	for doctype, fieldname in targets:
		if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, fieldname):
			continue
		for old, new in RENAMED.items():
			frappe.db.set_value(doctype, {fieldname: old}, fieldname, new, update_modified=False)


def _kanban():
	for name in frappe.get_all(
		"Kanban Board",
		filters={"reference_doctype": "Opportunity", "field_name": ["in", [STAGE_SELECT_FIELD, "sales_stage"]]},
		pluck="name",
	):
		board = frappe.get_doc("Kanban Board", name)
		columns, seen = [], set()
		for column in board.columns:
			column.column_name = RENAMED.get(column.column_name, column.column_name)
			if column.column_name not in seen:
				seen.add(column.column_name)
				columns.append(column)
		for idx, column in enumerate(columns, start=1):
			column.idx = idx
		board.set("columns", columns)
		board.flags.ignore_validate = True
		board.save(ignore_permissions=True)


def _saved_filters():
	"""Filters kept as JSON: saved list filters, Kanban boards, number cards, charts, and each user's last filters."""
	for doctype, link, field in (
		("List Filter", "reference_doctype", "filters"),
		("Kanban Board", "reference_doctype", "filters"),
		("Number Card", "document_type", "filters_json"),
		("Dashboard Chart", "document_type", "filters_json"),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		for row in frappe.get_all(doctype, filters={link: "Opportunity"}, fields=["name", field]):
			value = _replaced(row.get(field))
			if value != row.get(field):
				frappe.db.set_value(doctype, row.name, field, value, update_modified=False)

	for user, data in frappe.db.sql("select `user`, `data` from `__UserSettings` where `doctype` = 'Opportunity'"):
		value = _replaced(data)
		if value != data:
			frappe.db.sql(
				"update `__UserSettings` set `data` = %s where `user` = %s and `doctype` = 'Opportunity'", (value, user)
			)
	frappe.cache.delete_value("_user_settings")


def _replaced(text):
	"""Only in a filter on the stage: "Lost" is also a Status."""
	if not text or ("sales_stage" not in text and STAGE_SELECT_FIELD not in text):
		return text
	try:
		data = frappe.parse_json(text)
	except Exception:
		return text
	changed = _replace_in(data)
	return frappe.as_json(data, indent=None) if changed else text


def _replace_in(node):
	changed = False
	if isinstance(node, list):
		at = next((i for i, v in enumerate(node[:2]) if isinstance(v, str) and v in ("sales_stage", STAGE_SELECT_FIELD)), None)
		if at is not None:
			for i in range(at + 1, len(node)):
				if isinstance(node[i], list):
					value = list(dict.fromkeys(RENAMED.get(v, v) if isinstance(v, str) else v for v in node[i]))
				elif isinstance(node[i], str):
					value = ",".join(dict.fromkeys(RENAMED.get(v.strip(), v) for v in node[i].split(",")))
				else:
					continue
				if value != node[i]:
					node[i] = value
					changed = True
			return changed
		for value in node:
			changed = _replace_in(value) or changed
	elif isinstance(node, dict):
		for key, value in node.items():
			if key in ("sales_stage", STAGE_SELECT_FIELD):
				changed = _replace_in(pair := [key, value]) or changed
				node[key] = pair[1]
			else:
				changed = _replace_in(value) or changed
	return changed


def _set_stage(deal, stage, **values):
	values["sales_stage"] = stage
	if frappe.get_meta("Opportunity").has_field(STAGE_SELECT_FIELD):
		values[STAGE_SELECT_FIELD] = stage
	frappe.db.set_value("Opportunity", deal, values, update_modified=False)


def _qualified_deals(names):
	has_quotation = frappe.get_meta("Opportunity").has_field("alt_quotation")
	for name in names:
		if order_of_deal(name):
			continue
		quotation = frappe.db.get_value("Opportunity", name, "alt_quotation") if has_quotation else None
		stage = None
		if quotation and frappe.db.exists("Quotation", quotation):
			stage = sales_stage_for(frappe.get_doc("Quotation", quotation))
		_set_stage(name, stage or STAGE_DRAFT)


def _ordered_deals():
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
				"Quotation",
				filters={"name": ["in", quotations], "docstatus": 1, "opportunity": ["is", "set"]},
				pluck="opportunity",
			)
		)
	if frappe.get_meta("Sales Order").has_field("opportunity"):
		deals.update(
			frappe.get_all("Sales Order", filters={"docstatus": 1, "opportunity": ["is", "set"]}, pluck="opportunity")
		)
	count = 0
	for deal in deals:
		row = frappe.db.get_value("Opportunity", deal, ["sales_stage", "status"], as_dict=True)
		if row and row.status not in ("Lost", "Closed") and (row.sales_stage, row.status) != (STAGE_WON, WON_STATUS):
			_set_stage(deal, STAGE_WON, status=WON_STATUS)
			count += 1
	return count


def _zoho_proposals():
	"""Imported Deals still where the import put them, without a quotation, that Zoho had in Proposal/Price Quote."""
	path = frappe.get_app_path("alantech_erp", "zoho_import", "deals.xlsx")
	if not os.path.exists(path):
		return []
	from alantech_erp.sales.zoho_import import _record_id, _site_note_ids, clean, read_rows

	filters = {"sales_stage": "Quotation Sent"}
	if frappe.get_meta("Opportunity").has_field("alt_quotation"):
		filters["alt_quotation"] = ["is", "not set"]
	sent = set(frappe.get_all("Opportunity", filters=filters, pluck="name"))
	if not sent:
		return []
	on_site = _site_note_ids("Opportunity")
	names = {on_site.get(_record_id(r)) for r in read_rows(path) if clean(r.get("Stage")) == STAGE_PROPOSAL}
	return sorted(names & sent)


def _delete_old_stages():
	for old in RENAMED:
		if frappe.db.exists("Sales Stage", old):
			frappe.delete_doc("Sales Stage", old, ignore_permissions=True, force=True)
