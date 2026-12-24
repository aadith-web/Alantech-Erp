# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Compare filter of the Sales & CRM dashboard: 2 to 4 territories, branches, salespersons, companies
or periods side by side (SalesCompare.vue in alantech_branding), with an Excel download.

Every column is the dashboard's own scope with one filter replaced (sales_dashboard._context), so a
column shows the same numbers as the dashboard filtered by that value, and the same role rules apply:
    Sales Manager Dashboard  what the user may read; salespersons of their own team only
    My Sales Dashboard       the user's own records; no Branch or Salesperson comparison
    Gross profit / margin    only with the role permission to read Estimation
    A document type the user cannot read is left out, not shown as zero.

Targets belong to people, so they are left out when a territory or a company is compared or a
territory filter is set. Open opportunities are as of today, so they are left out between periods.
"""

import frappe
from frappe import _
from frappe.utils import cstr, flt, format_date

from alantech_erp.api import sales_dashboard as sd

MIN_ITEMS, MAX_ITEMS = 2, 4
DIMENSIONS = {
	"territory": {"label": "Territory", "doctype": "Territory", "options": "territories"},
	"branch": {"label": "Branch", "doctype": "Branch", "options": "branches", "manager": True},
	"sales_person": {"label": "Salesperson", "doctype": "Sales Person", "options": "sales_persons", "manager": True},
	"company": {"label": "Company", "doctype": "Company", "options": "companies"},
	"period": {"label": "Period", "options": "periods"},
}
FILTERS = ("company", "branch", "sales_person", "territory", "period", "from_date", "to_date")


@frappe.whitelist()
def get_comparison_options():
	"""What this user may compare, and the filters that apply to every column."""
	_check_access()
	ctx = sd._context(None, None, None, None, None, None, None)
	return _options(ctx)


@frappe.whitelist()
def get_sales_comparison(compare_by, items, company=None, branch=None, sales_person=None, territory=None,
		period=None, from_date=None, to_date=None):
	_check_access()
	filters = dict(company=company, branch=branch, sales_person=sales_person, territory=territory,
		period=period, from_date=from_date, to_date=to_date)
	filters = {k: v or None for k, v in filters.items()}
	base = sd._context(*(filters[k] for k in FILTERS))
	options = _options(base)
	items = _check_items(compare_by, items, options)
	if not base.manager:
		filters["branch"] = filters["sales_person"] = None  # own records only

	filters[compare_by] = None
	labels = {o["value"]: o["label"] for o in options["values"][compare_by]}
	with_target = compare_by not in ("territory", "company") and not filters["territory"]
	columns, figures = [], []
	for item in items:
		ctx = sd._context(*({**filters, compare_by: item}[k] for k in FILTERS))
		columns.append({"value": item, "label": labels[item], "from_date": str(ctx.start), "to_date": str(ctx.end)})
		figures.append(_figures(ctx, with_target, open_today=compare_by != "period"))

	return {
		"compare_by": compare_by,
		"compare_label": _(DIMENSIONS[compare_by]["label"]),
		"columns": columns,
		"rows": _rows(figures),
		"filters": _filter_text(filters, options, columns[0] if compare_by != "period" else None),
		"currency": sd._currency(filters["company"] or (items[0] if compare_by == "company" else None)),
		"mixed_currency": compare_by == "company"
			and len({frappe.get_cached_value("Company", c, "default_currency") for c in items}) > 1,
		"own_records": not base.manager,
	}


@frappe.whitelist()
def export_sales_comparison(compare_by, items, company=None, branch=None, sales_person=None, territory=None,
		period=None, from_date=None, to_date=None):
	"""The same comparison as an Excel file."""
	from frappe.utils.xlsxutils import build_xlsx_response

	data = get_sales_comparison(compare_by, items, company, branch, sales_person, territory, period, from_date, to_date)
	two = len(data["columns"]) == 2
	sheet = [[_("Sales Comparison by {0}").format(data["compare_label"])]]
	sheet += [[f["label"], f["value"]] for f in data["filters"]]
	if data["own_records"]:
		sheet.append([_("Records"), _("Own records only")])
	currency = "" if data["mixed_currency"] else data["currency"]["code"] or ""
	sheet += [[], [_("Figure"), _("Unit"), *(c["label"] for c in data["columns"])] + ([_("Difference"), _("Change %")] if two else [])]
	for row in data["rows"]:
		unit = {"currency": currency, "percent": "%"}.get(row["format"], _("Count"))
		line = [_(row["label"]), unit, *("" if v["value"] is None else v["value"] for v in row["values"])]
		if two:
			line += ["" if row[k] is None else row[k] for k in ("difference", "change_pct")]
		sheet.append(line)
	build_xlsx_response(sheet, "Sales Comparison")


# ====================================================================== who and what
def _check_access():
	if not any(sd._can(dt) for dt in ("Lead", "Opportunity", "Quotation", "Sales Order")):
		frappe.throw(_("You do not have access to sales records."), frappe.PermissionError)


def _options(ctx):
	options = sd._options(ctx)
	values = {key: options.get(d["options"]) or [] for key, d in DIMENSIONS.items()}
	values["period"] = [o for o in values["period"] if o["value"] != "custom"]
	dimensions = [
		{"value": key, "label": _(d["label"])}
		for key, d in DIMENSIONS.items()
		if len(values[key]) >= MIN_ITEMS and (ctx.manager or not d.get("manager"))
	]
	return {
		"dimensions": dimensions,
		"values": values,
		"periods": options["periods"],
		"manager": ctx.manager,
		"max_items": MAX_ITEMS,
	}


def _check_items(compare_by, items, options):
	if compare_by not in {d["value"] for d in options["dimensions"]}:
		frappe.throw(_("You cannot compare by {0}.").format(frappe.bold(cstr(compare_by))), frappe.PermissionError)
	items = list(dict.fromkeys(cstr(i) for i in frappe.parse_json(items) or [] if i))
	if not MIN_ITEMS <= len(items) <= MAX_ITEMS:
		frappe.throw(_("Pick {0} to {1} different values to compare.").format(MIN_ITEMS, MAX_ITEMS))
	allowed = {o["value"] for o in options["values"][compare_by]}  # salespersons: the user's own team
	for item in items:
		if item not in allowed:
			frappe.throw(_("You cannot compare {0}.").format(frappe.bold(frappe.utils.escape_html(item))), frappe.PermissionError)
	return items


def _filter_text(filters, options, column):
	"""The common filters in words, for the report header."""
	out = []
	for key in ("company", "branch", "sales_person", "territory"):
		if filters.get(key):
			label = next((o["label"] for o in options["values"][key] if o["value"] == filters[key]), filters[key])
			out.append({"label": _(DIMENSIONS[key]["label"]), "value": label})
	if column:
		out.append({"label": _("Period"), "value": f"{format_date(column['from_date'])} - {format_date(column['to_date'])}"})
	return out


# ====================================================================== figures
def _figures(ctx, with_target, open_today):
	"""[(label, format, higher is better (None: neither), value, route)] of one column."""
	out = []

	def add(label, fmt, value, route=None, better=True):
		out.append(frappe._dict(label=label, format=fmt, value=value, route=route, better=better))

	between = ["between", [str(ctx.start), str(ctx.end)]]
	if sd._can("Lead"):
		leads = sd.rows(ctx, "Lead", ["status"], [sd._period("creation", ctx)])
		converted = [l.name for l in leads if l.status in sd.CONVERTED_LEAD]
		add("New Leads", "count", len(leads), sd.route(ctx, "Lead", {"creation": between}, [l.name for l in leads]))
		add("Lead Conversion", "percent", round(len(converted) * 100 / len(leads), 1) if leads else None,
			sd.route(ctx, "Lead", {"creation": between, "status": ["in", sd.CONVERTED_LEAD]}, converted))

	if sd._can("Opportunity"):
		if open_today:
			opps = sd._open_opportunities(ctx)
			route = sd.route(ctx, "Opportunity", {"status": ["in", sd.OPEN_OPPORTUNITY]}, [o.name for o in opps])
			add("Open Deals (today)", "count", len(opps), route)
			add("Pipeline Value (today)", "currency", sum(flt(o.base_opportunity_amount) for o in opps), route)
			add("Weighted Pipeline (today)", "currency",
				sum(flt(o.base_opportunity_amount) * flt(o.probability) / 100 for o in opps), route)
		won, lost = sd._conversion(ctx)
		add("Win Rate", "percent", sd._rate(len(won), len(lost)) if won or lost else None)
		add("Lost Deals", "currency", sum(flt(o.base_opportunity_amount) for o in lost),
			sd.route(ctx, "Opportunity", {"name": ["in", [o.name for o in lost] or [sd.NONE]]}, [o.name for o in lost]), better=False)

	if sd._can("Quotation"):
		quotes = sd._quotations(ctx, [["docstatus", "=", 1]])
		route = sd.route(ctx, "Quotation", {"docstatus": 1, "transaction_date": between}, [q.name for q in quotes])
		add("Quotations Submitted", "count", len(quotes), route)
		add("Quoted Value", "currency", sum(flt(q.base_net_total) for q in quotes), route)
		if ctx.margin:
			margins = sd._margins(ctx, quotes)
			value = sum(flt(q.base_net_total) for q in quotes if q.name in margins)
			profit = sum(m.profit for m in margins.values())
			add("Estimated Gross Profit", "currency", profit)
			add("Estimated Margin", "percent", round(profit * 100 / value, 1) if value else None)

	if sd._can("Sales Order"):
		orders = sd._sales_orders(ctx, ctx.start, ctx.end)
		booked = sum(o.amount for o in orders)
		route = sd.route(ctx, "Sales Order", {"docstatus": 1, "transaction_date": between}, [o.name for o in orders])
		add("Sales Orders", "count", len(orders), route)
		add("Booked Revenue", "currency", booked, route)
		add("Average Order Value", "currency", booked / len(orders) if orders else None)
		if with_target:
			target = sd._target(ctx, ctx.start, ctx.end)
			add("Sales Target", "currency", target, better=None)
			add("Target Achieved", "percent", round(booked * 100 / target, 1) if target else None)
	return out


def _rows(figures):
	"""One row per figure; with two columns also first minus second, and the best column."""
	out = []
	for cells in zip(*figures):
		first = cells[0]
		values = [c.value for c in cells]
		row = {
			"label": first.label,
			"format": first.format,
			"values": [{"value": c.value, "route": c.route} for c in cells],
			"best": None,
			"difference": None,
			"change_pct": None,
		}
		known = [v for v in values if v is not None]
		if first.better is not None and len(known) == len(values) and len(set(known)) > 1:
			row["best"] = [i for i, v in enumerate(values) if v == (max if first.better else min)(known)]
		if len(values) == 2 and len(known) == 2:
			row["difference"] = round(values[0] - values[1], 2)
			if values[1] and first.format != "percent":  # percent rows: the difference is in points
				row["change_pct"] = round((values[0] - values[1]) * 100 / values[1], 1)
		out.append(row)
	return out
