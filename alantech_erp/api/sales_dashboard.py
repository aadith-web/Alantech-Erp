# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Data for the Sales & CRM home dashboards (SalesManagerDashboard.vue / MySalesDashboard.vue in
alantech_branding), shown at /desk/sales-and-crm/dashboard-view/CRM (ClickUp 14yr2e5942j).

Which dashboard: users with the Sales Manager or System Manager role (Sales Manager, Sales Director,
Managing Director) get the Sales Manager Dashboard; everyone else the My Sales Dashboard.

Common filters: Company, Branch, Salesperson, Territory and Reporting Period.
    Branch       sales documents carry no branch: it picks the Sales Persons whose Employee is in
                 that branch, then works like the Salesperson filter
    Salesperson  that Sales Person and everyone below them in the Sales Person tree:
                 Opportunity / Quotation by alt_sales_person, Sales Order by its Sales Team,
                 Lead / Sales Activity by the people's users (lead_owner / activity_owner)
    Territory    Lead, Opportunity, Quotation, Sales Order
    Period       this_month, last_month, this_quarter, this_fy (default), last_fy, custom

Whose records:
    Sales Manager Dashboard  what the user may read (sales/hierarchy.py: their team; Sales
                             Director, Managing Director and System Manager: everything)
    My Sales Dashboard       only the user's own: created by, owned (lead_owner,
                             opportunity_owner, activity_owner), assigned to, their Sales Person on
                             it, or explicitly shared with them. The Salesperson filter is fixed
                             to their own Sales Person.

Amounts are in company currency (base_* fields). Booked = submitted Sales Orders (base net total,
split by the Sales Team allocation % when filtered by people); targets come from Sales Person >
Sales Targets (sales/forecast.py, monthly distribution, a group's own target stands for its team).

Sales Revenue (card): booked from the start of the financial year to today, not the chosen period, and its
percentage of the Sales Orders of all salespeople (_sales_revenue).

Gross profit / margin (Estimation profit on the quotation) is returned only to users whose role
may read Estimation (can_see_margin): margins follow role permissions, not shares.

Every KPI and "View All" carries a route: ["List", doctype, {field: value | [op, value]}], opened
by goRoute (dashboardHelpers.js). For the My Sales Dashboard the route lists the exact records
counted (name in [...]), so the list matches the card.
"""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_months,
	cint,
	date_diff,
	flt,
	get_datetime,
	get_first_day,
	get_last_day,
	getdate,
	strip_html_tags,
	today,
)

from frappe.share import get_shared

from alantech_erp.sales import forecast

MANAGER_ROLES = {"Sales Manager", "System Manager"}
OPEN_OPPORTUNITY = ["Open", "Replied", "Quotation"]
WON_OPPORTUNITY = "Converted"
OPEN_LEAD_EXCLUDED = ["Converted", "Do Not Contact", "Opportunity", "Quotation", "Lost Quotation", "Inactive"]
CONVERTED_LEAD = ["Opportunity", "Quotation", "Converted", "Lost Quotation"]
OPEN_QUOTATION = ["Open", "Replied"]
ORDERED_QUOTATION = ["Ordered", "Partially Ordered"]
AWAITING_QUALIFICATION = ["Unqualified", "In Process"]

ROW_LIMIT = 5
STAGNANT_DAYS = 30  # an open opportunity not touched for this long needs attention
EXPIRY_DAYS = 7  # quotations expiring within
CLOSING_DAYS = 30  # expected closures within (My Sales Dashboard)
FOLLOW_UP_DAYS = 7  # upcoming follow-ups / activities within
FORECAST_MONTHS = 3
LOW_MARGIN_PCT = 10.0
MAX_ROUTE_NAMES = 500

PERIODS = OrderedDict(
	[
		("this_month", "This Month"),
		("last_month", "Last Month"),
		("this_quarter", "This Quarter"),
		("this_fy", "This Financial Year"),
		("last_fy", "Last Financial Year"),
		("custom", "Custom"),
	]
)
DEFAULT_PERIOD = "this_fy"

# how each doctype is scoped by the filters
SCOPE = {
	"Lead": {"user_field": "lead_owner", "territory": True, "company": True},
	"Opportunity": {"user_field": "opportunity_owner", "person": "alt_sales_person", "territory": True, "company": True},
	"Quotation": {"person": "alt_sales_person", "territory": True, "company": True},
	"Sales Order": {"person": "sales_team", "territory": True, "company": True},
	"Sales Activity": {"user_field": "activity_owner"},
}
NONE = "__none__"  # a name no record has: an empty "in" list


# ====================================================================== entry point
@frappe.whitelist()
def get_sales_dashboard(company=None, branch=None, sales_person=None, territory=None, period=None,
		from_date=None, to_date=None):
	ctx = _context(company, branch, sales_person, territory, period, from_date, to_date)
	data = _manager(ctx) if ctx.manager else _executive(ctx)
	data.update(
		view="manager" if ctx.manager else "executive",
		filters={
			"company": ctx.company or "",
			"branch": ctx.branch or "",
			"sales_person": ctx.sales_person or "",
			"territory": ctx.territory or "",
			"period": ctx.period,
		},
		period={"key": ctx.period, "label": PERIODS[ctx.period], "from_date": str(ctx.start), "to_date": str(ctx.end)},
		options=_options(ctx),
		currency=_currency(ctx.company),
		can_see_margin=ctx.margin,
		user={"name": ctx.user, "full_name": frappe.utils.get_fullname(ctx.user), "sales_person": ctx.my_person},
	)
	return data


def is_manager(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(MANAGER_ROLES & set(frappe.get_roles(user)))


def can_see_margin(user=None):
	"""Role permission to read Estimation (costing / margin), not a share of one record."""
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True
	if not frappe.db.exists("DocType", "Estimation"):
		return False
	from frappe.permissions import get_role_permissions

	return bool(get_role_permissions(frappe.get_meta("Estimation"), user=user).get("read"))


# ====================================================================== context
def _context(company, branch, sales_person, territory, period, from_date, to_date):
	from alantech_erp.sales.hierarchy import sales_person_of_user

	user = frappe.session.user
	manager = is_manager(user)
	period = period if period in PERIODS else DEFAULT_PERIOD
	start, end = period_bounds(period, from_date, to_date, company)
	me = sales_person_of_user(user)
	ctx = frappe._dict(
		user=user,
		manager=manager,
		today=getdate(today()),
		company=company or None,
		branch=branch or None,
		territory=territory or None,
		period=period,
		start=start,
		end=end,
		my_person=me.name if me else None,
		margin=can_see_margin(user),
		root=forecast.roots_for_user(user),
	)
	if manager:
		ctx.sales_person = sales_person or None
		if ctx.sales_person:
			forecast.check_root_allowed(ctx.sales_person, user)
	else:
		ctx.sales_person = ctx.my_person  # an executive sees their own figures only
	ctx.persons = _people_in_scope(ctx)
	ctx.users = _users_of(ctx.persons) if ctx.persons is not None else None
	return ctx


def period_bounds(period, from_date=None, to_date=None, company=None):
	t = getdate(today())
	if period == "custom" and from_date and to_date:
		a, b = getdate(from_date), getdate(to_date)
		return (a, b) if a <= b else (b, a)
	if period == "this_month":
		return getdate(get_first_day(t)), getdate(get_last_day(t))
	if period == "last_month":
		last = add_months(t, -1)
		return getdate(get_first_day(last)), getdate(get_last_day(last))
	fy_start, fy_end = _fiscal_year(t, company)
	if period == "this_quarter":
		months = (t.year - fy_start.year) * 12 + t.month - fy_start.month
		q_start = getdate(add_months(fy_start, months // 3 * 3))
		return q_start, getdate(add_days(add_months(q_start, 3), -1))
	if period == "last_fy":
		# the 12 months before this one (its Fiscal Year record may not exist)
		return getdate(add_months(fy_start, -12)), getdate(add_days(fy_start, -1))
	return fy_start, fy_end


def _fiscal_year(d, company=None):
	try:
		from erpnext.accounts.utils import get_fiscal_year

		fy = get_fiscal_year(d, company=company, as_dict=True, verbose=0)
		return getdate(fy.year_start_date), getdate(fy.year_end_date)
	except Exception:
		d = getdate(d)
		return getdate(f"{d.year}-01-01"), getdate(f"{d.year}-12-31")


def _people_in_scope(ctx):
	"""Sales Persons the figures are limited to, or None (no people filter). An executive: their own
	Sales Person only (their records are picked by _mine, not by the team below them)."""
	if not ctx.manager:
		return {ctx.my_person} if ctx.my_person else set()
	persons = None
	if ctx.sales_person:
		persons = _subtree(ctx.sales_person)
	if ctx.branch:
		in_branch = _branch_people(ctx.branch)
		persons = in_branch if persons is None else persons & in_branch
	return persons


def _subtree(person):
	lft, rgt = frappe.db.get_value("Sales Person", person, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return set()
	return set(frappe.get_all("Sales Person", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name"))


def _branch_people(branch):
	employees = frappe.get_all("Employee", filters={"branch": branch}, pluck="name")
	if not employees:
		return set()
	return set(frappe.get_all("Sales Person", filters={"employee": ["in", employees]}, pluck="name"))


def _users_of(persons):
	if not persons:
		return set()
	employees = frappe.get_all("Sales Person", filters={"name": ["in", list(persons)]}, pluck="employee")
	employees = [e for e in employees if e]
	if not employees:
		return set()
	return {u for u in frappe.get_all("Employee", filters={"name": ["in", employees]}, pluck="user_id") if u}


# ====================================================================== reading records
def _can(doctype):
	return bool(frappe.db.exists("DocType", doctype)) and frappe.has_permission(doctype, "read")


def _so_names_of(persons):
	if not persons:
		return []
	return list(
		set(
			frappe.get_all(
				"Sales Team",
				filters={"parenttype": "Sales Order", "sales_person": ["in", list(persons)]},
				pluck="parent",
			)
		)
	)


def _base_filters(ctx, doctype):
	spec = SCOPE[doctype]
	filters = []
	if spec.get("company") and ctx.company:
		filters.append([doctype, "company", "=", ctx.company])
	if spec.get("territory") and ctx.territory:
		filters.append([doctype, "territory", "=", ctx.territory])
	if ctx.persons is not None and ctx.manager:
		filters += _people_filters(ctx, doctype)
	return filters


def _people_filters(ctx, doctype):
	spec = SCOPE[doctype]
	persons = list(ctx.persons or [])
	if spec.get("person") == "alt_sales_person":
		return [[doctype, "alt_sales_person", "in", persons or [NONE]]]
	if spec.get("person") == "sales_team":
		return [[doctype, "name", "in", _so_names_of(persons) or [NONE]]]
	if spec.get("user_field"):
		return [[doctype, spec["user_field"], "in", list(ctx.users or []) or [NONE]]]
	return []


def _mine(ctx, doctype):
	"""Or-filters: the executive's own, assigned or shared records."""
	spec = SCOPE[doctype]
	user = ctx.user
	ors = [[doctype, "owner", "=", user], [doctype, "_assign", "like", f'%"{user}"%']]
	if spec.get("user_field"):
		ors.append([doctype, spec["user_field"], "=", user])
	if ctx.my_person and spec.get("person") == "alt_sales_person":
		ors.append([doctype, "alt_sales_person", "=", ctx.my_person])
	if ctx.my_person and spec.get("person") == "sales_team":
		ors.append([doctype, "name", "in", _so_names_of({ctx.my_person}) or [NONE]])
	shared = get_shared(doctype, user)
	if shared:
		ors.append([doctype, "name", "in", shared])
	return ors


def rows(ctx, doctype, fields, filters=None, order_by=None, limit=0):
	"""Records of `doctype` in the dashboard's scope (permissions applied), or [] without read."""
	if not _can(doctype):
		return []
	all_filters = _base_filters(ctx, doctype) + [[doctype, *f] if len(f) == 3 else f for f in (filters or [])]
	fields = list(dict.fromkeys(["name", *fields]))
	kwargs = dict(fields=fields, filters=all_filters, order_by=order_by or f"`tab{doctype}`.modified desc")
	if limit:
		kwargs["limit_page_length"] = limit
	else:
		kwargs["limit_page_length"] = 0
	if not ctx.manager:
		kwargs["or_filters"] = _mine(ctx, doctype)
	return frappe.get_list(doctype, **kwargs)


def route(ctx, doctype, extra=None, names=None):
	"""List route for a card. Managers: field filters; executives: the exact records."""
	if not _can(doctype):
		return None
	if not ctx.manager and names is not None and len(names) <= MAX_ROUTE_NAMES:
		return ["List", doctype, {"name": ["in", list(names) or [NONE]]}]
	filters = {}
	for f in _base_filters(ctx, doctype):
		_dt, field, op, value = f
		filters[field] = [op, value] if op != "=" else value
	for field, value in (extra or {}).items():
		filters[field] = value
	return ["List", doctype, filters]


def _period(field, ctx):
	return [field, "between", [str(ctx.start), str(ctx.end)]]


# ====================================================================== shared sections
def _open_opportunities(ctx):
	return rows(
		ctx,
		"Opportunity",
		[
			"title", "party_name", "customer_name", "opportunity_from", "sales_stage", "status",
			"base_opportunity_amount", "probability", "expected_closing", "alt_sales_person",
			"opportunity_owner", "modified",
		],
		[["status", "in", OPEN_OPPORTUNITY]],
		order_by="`tabOpportunity`.base_opportunity_amount desc",
	)


def _stage_order():
	"""({stage: position in the pipeline}, [CRM Settings stages in that order, without the lost ones]).

	By probability; stages with the same one in the order of the CRM Settings > Deal Stages table."""
	from alantech_erp.sales import LOST_STAGES
	from alantech_erp.sales.forecast import stage_settings

	stages = frappe.get_all("Sales Stage", fields=["name", "alt_default_probability"]) if frappe.db.exists(
		"DocType", "Sales Stage"
	) else []
	from alantech_erp.sales.forecast import stage_settings

	# order = {s.name: flt(s.get("alt_default_probability")) for s in stages}
	# order.update({stage: probability for stage, (_category, probability) in stage_settings().items()})  # CRM Settings
	# return order
	configured = stage_settings()
	probability = {s.name: flt(s.get("alt_default_probability")) for s in stages}
	probability.update({stage: value for stage, (_category, value) in configured.items()})
	table = {stage: i for i, stage in enumerate(configured)}
	ordered = sorted(probability, key=lambda s: (probability[s], table.get(s, len(table)), s))
	return {stage: i for i, stage in enumerate(ordered)}, [s for s in ordered if s in table and s not in LOST_STAGES]


def _pipeline(ctx, opportunities):
	"""Total value and funnel of the open Deals and the won ones (their Sales Order is submitted)."""
	won = rows(ctx, "Opportunity", ["sales_stage", "status", "base_opportunity_amount"],
		[["status", "=", WON_OPPORTUNITY], ["sales_stage", "is", "set"]])
	deals = [*opportunities, *won]
	return {"total": sum(flt(o.base_opportunity_amount) for o in deals), "stages": _funnel(ctx, deals)}


def _funnel(ctx, opportunities):
	"""Open and won Deals as a funnel: a stage's count and value are the Deals that reached it, so those now in
	it and in every later stage. in_stage / in_stage_value: only the Deals now in it."""
	if not opportunities:
		return []
	order, configured = _stage_order()
	no_stage = _("No Stage")
	# every stage of the pipeline is a step, also one with no Deal in it now
	groups = {stage: [] for stage in configured}
	for o in opportunities:
		groups.setdefault(o.sales_stage or no_stage, []).append(o)

	open_deals = {"status": ["in", [*OPEN_OPPORTUNITY, WON_OPPORTUNITY]]}
	out, reached, later = [], [], []
	for stage in sorted(groups, key=lambda s: (order.get(s, -1), s), reverse=True):  # last stage first
		here = groups[stage]
		reached = here + reached
		known = stage in order
		later = [stage, *later]
		out.append({
			"stage": stage,
			"count": len(reached),
			"value": sum(flt(o.base_opportunity_amount) for o in reached),
			"in_stage": len(here),
			"in_stage_value": sum(flt(o.base_opportunity_amount) for o in here),
			# Deals without a stage come first: that step is every open Deal
			"route": route(ctx, "Opportunity", {**open_deals, **({"sales_stage": ["in", later]} if known else {})},
				[o.name for o in reached]),
			"in_stage_route": route(ctx, "Opportunity",
				{**open_deals, "sales_stage": stage if known else ["is", "not set"]}, [o.name for o in here]),
		})
	return out[::-1]


def _party(row):
	return row.get("customer_name") or row.get("party_name") or ""


def _person_names(persons):
	persons = [p for p in set(persons) if p]
	if not persons:
		return {}
	return dict(frappe.get_all("Sales Person", filters={"name": ["in", persons]}, fields=["name", "sales_person_name"], as_list=True))


def _full_names(users):
	users = [u for u in set(users) if u]
	if not users:
		return {}
	return dict(frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"], as_list=True))


def _opportunity_rows(ctx, opportunities, limit=ROW_LIMIT):
	people = _person_names(o.alt_sales_person for o in opportunities[:limit])
	owners = _full_names(o.opportunity_owner for o in opportunities[:limit])
	return [
		{
			"name": o.name,
			"title": o.title or o.name,
			"customer": _party(o),
			"value": flt(o.base_opportunity_amount),
			"stage": o.sales_stage or "",
			"probability": flt(o.probability),
			"expected_closing": str(o.expected_closing or ""),
			"sales_person": people.get(o.alt_sales_person) or owners.get(o.opportunity_owner) or "",
			"route": ["Form", "Opportunity", o.name],
		}
		for o in opportunities[:limit]
	]


def _quotations(ctx, extra_filters, period=True, fields=()):
	filters = list(extra_filters)
	if period:
		filters.append(_period("transaction_date", ctx))
	return rows(
		ctx,
		"Quotation",
		[
			"party_name", "customer_name", "transaction_date", "valid_till", "status", "docstatus",
			"workflow_state", "base_grand_total", "base_net_total", "alt_estimation", "alt_sales_person",
			"owner", *fields,
		],
		filters,
		order_by="`tabQuotation`.transaction_date desc",
	)


def _pending_approval(q):
	return q.docstatus == 0 and str(q.workflow_state or "").startswith("Pending")


def _expiring(ctx, quotations):
	limit = add_days(ctx.today, EXPIRY_DAYS)
	return [
		q for q in quotations
		if q.docstatus == 1 and q.status in OPEN_QUOTATION and q.valid_till
		and ctx.today <= getdate(q.valid_till) <= getdate(limit)
	]


def _sales_orders(ctx, start, end):
	orders = rows(
		ctx,
		"Sales Order",
		["transaction_date", "base_net_total", "customer", "customer_name", "status"],
		[["docstatus", "=", 1], ["transaction_date", "between", [str(start), str(end)]]],
		order_by="`tabSales Order`.transaction_date asc",
	)
	share = _allocation(ctx, [o.name for o in orders])
	for o in orders:
		o.amount = flt(o.base_net_total) * share.get(o.name, 1.0)
	return orders


def _allocation(ctx, names):
	"""{sales order: share of it that belongs to the people in scope} (1.0 without a people filter)."""
	people = ctx.persons if ctx.persons else ({ctx.my_person} if ctx.my_person and not ctx.manager else None)
	if not people or not names:
		return {}
	out = {}
	for r in frappe.get_all(
		"Sales Team",
		filters={"parenttype": "Sales Order", "parent": ["in", names], "sales_person": ["in", list(people)]},
		fields=["parent", "allocated_percentage"],
	):
		out[r.parent] = out.get(r.parent, 0.0) + flt(r.allocated_percentage) / 100
	return out


def _sales_revenue(ctx):
	"""Sales Revenue card: sales of the salesperson (or team) from the start of this financial year to today,
	whatever the Reporting Period, and their share of the Sales Orders of all salespeople (same Company /
	Territory).

	By the orders' Sales Team and its allocation %, so an order a colleague entered counts too, even one the
	user may not open. Record permissions are left out on purpose: only the user's own amount (a manager: the
	people below them, or the one picked) and the percentage are returned."""
	from alantech_erp.sales.hierarchy import visible_users

	start = _fiscal_year(ctx.today, ctx.company)[0]
	period = {"docstatus": 1, "transaction_date": ["between", [str(start), str(ctx.today)]]}
	out = {"value": 0.0, "count": 0, "pct": None, "from_date": str(start), "route": None}
	if not _can("Sales Order"):
		return out
	filters = dict(period, **{f: ctx[f] for f in ("company", "territory") if ctx[f]})
	orders = dict(frappe.get_all("Sales Order", filters=filters, fields=["name", "base_net_total"], as_list=True))
	total = sum(flt(v) for v in orders.values())

	people = ctx.persons
	if people is None and ctx.root:
		people = _subtree(ctx.root)  # a Sales Manager without a filter: their team
	elif people is None and visible_users(ctx.user) is not None:
		people = set()  # restricted, but not in the Sales Person tree: not the company's total
	if people is None:
		amounts = {name: flt(v) for name, v in orders.items()}
	else:
		amounts = {}
		team = frappe.get_all(
			"Sales Team",
			filters={"parenttype": "Sales Order", "sales_person": ["in", list(people) or [NONE]]},
			fields=["parent", "allocated_percentage"],
		)
		for r in team:
			if r.parent in orders:
				amounts[r.parent] = amounts.get(r.parent, 0.0) + flt(orders[r.parent]) * flt(r.allocated_percentage) / 100
	value = sum(amounts.values())
	out.update(
		value=value,
		count=len(amounts),
		pct=round(value * 100 / total, 1) if total else None,
		route=route(ctx, "Sales Order", period, list(amounts)),
	)
	return out


def _activities(ctx, extra_filters, limit=0, order_by=None):
	return rows(
		ctx,
		"Sales Activity",
		[
			"activity_type", "subject", "status", "party_name", "contact_person", "reference_doctype",
			"reference_name", "activity_owner", "activity_date", "follow_up_date", "follow_up_done",
			"call_purpose", "location",
		],
		[["status", "=", "Open"], *extra_filters],
		order_by=order_by or "`tabSales Activity`.activity_date asc",
		limit=limit,
	)


def _due(a):
	if a.follow_up_date and not cint(a.follow_up_done):
		return getdate(a.follow_up_date)
	return getdate(a.activity_date) if a.activity_date else None


def _activity_row(a, owners, ctx):
	due = _due(a)
	return {
		"name": a.name,
		"type": a.activity_type or "",
		"subject": a.subject or a.call_purpose or a.activity_type or "",
		"customer": a.party_name or a.reference_name or "",
		"reference": [a.reference_doctype, a.reference_name] if a.reference_doctype and a.reference_name else None,
		"contact": a.contact_person or "",
		"owner": owners.get(a.activity_owner) or a.activity_owner or "",
		"due": str(due or ""),
		"time": str(get_datetime(a.activity_date).strftime("%H:%M")) if a.activity_date else "",
		"datetime": str(a.activity_date or ""),
		"days_overdue": date_diff(ctx.today, due) if due and due < ctx.today else 0,
		"location": a.location or "",
		"route": ["Form", "Sales Activity", a.name],
	}


def _open_activities(ctx):
	"""Open activities with their due date, oldest first."""
	acts = _activities(ctx, [])
	for a in acts:
		a.due = _due(a)
	return [a for a in acts if a.due]


def _months(ctx, start=None, end=None):
	return forecast.months_between(start or ctx.start, end or ctx.end)[:24]


def _target(ctx, start, end):
	"""Target of the people in scope for [start, end] (a group's own target stands for its team)."""
	root = ctx.root
	if not ctx.manager:
		if not ctx.my_person:
			return 0.0
		root = ctx.my_person
	elif ctx.persons is not None and not ctx.persons:
		return 0.0  # a branch without Sales Persons: nobody's target, not everybody's
	try:
		people = forecast.get_forecast(company=ctx.company, from_date=start, to_date=end, root=root)
	except Exception:
		return 0.0
	scope = ctx.persons if ctx.persons else {p.name for p in people}
	return sum(flt(p.target) for p in people if p.name in scope and p.parent not in scope)


def _cumulative(ctx, orders):
	"""Booked vs target per month of the period, both cumulative."""
	out, booked, target = [], 0.0, 0.0
	by_month = {}
	for o in orders:
		key = getdate(o.transaction_date).replace(day=1)
		by_month[key] = by_month.get(key, 0.0) + o.amount
	for month in _months(ctx):
		m_end = min(getdate(get_last_day(month)), ctx.end)
		m_start = max(month, ctx.start)
		booked += by_month.get(month, 0.0)
		target += _target(ctx, m_start, m_end)
		out.append({"month": str(month), "booked": booked, "target": target, "month_booked": by_month.get(month, 0.0)})
	return out


def _conversion(ctx):
	"""(won, lost) opportunities of the period: won on their Won Date (sales/forecast.py; without
	it, Converted in the period), lost on their Lost On date."""
	meta = frappe.get_meta("Opportunity")
	if meta.has_field(forecast.WON_DATE_FIELD):
		won_filters = [_period(forecast.WON_DATE_FIELD, ctx)]
	else:
		won_filters = [["status", "=", "Converted"], _period("modified", ctx)]
	won = rows(ctx, "Opportunity", ["alt_sales_person", "status"], won_filters)
	lost = rows(ctx, "Opportunity", ["alt_sales_person", "status", "base_opportunity_amount", "order_lost_reason"],
		[["status", "=", "Lost"], _period("lost_on" if meta.has_field("lost_on") else "modified", ctx)])
	return won, lost


def _rate(won, lost):
	total = won + lost
	return round(won * 100.0 / total, 1) if total else 0.0


def _margins(ctx, quotations):
	"""Estimation profit of the quotations, {quotation: (profit, profit_pct, cost)}."""
	if not ctx.margin:
		return {}
	estimations = {q.alt_estimation for q in quotations if q.get("alt_estimation")}
	if not estimations:
		return {}
	est = {
		e.name: e
		for e in frappe.get_all(
			"Estimation",
			filters={"name": ["in", list(estimations)]},
			fields=["name", "profit_amount", "profit_pct", "cost_price", "total_amount"],
		)
	}
	out = {}
	for q in quotations:
		e = est.get(q.get("alt_estimation"))
		if e:
			out[q.name] = frappe._dict(profit=flt(e.profit_amount), pct=flt(e.profit_pct), cost=flt(e.cost_price))
	return out


def _notifications(ctx, limit=ROW_LIMIT):
	logs = frappe.get_all(
		"Notification Log",
		filters={"for_user": ctx.user},
		fields=["name", "subject", "document_type", "document_name", "type", "creation", "read", "from_user"],
		order_by="creation desc",
		limit_page_length=limit,
	)
	return [
		{
			"name": n.name,
			"subject": strip_html_tags(n.subject or "")[:160],
			"type": n.type or "",
			"time": str(n.creation),
			"read": cint(n.read),
			"route": ["Form", n.document_type, n.document_name] if n.document_type and n.document_name else None,
		}
		for n in logs
	]


# ====================================================================== Sales Manager Dashboard
def _manager(ctx):
	opps = _open_opportunities(ctx)
	opp_names = [o.name for o in opps]
	pipeline = sum(flt(o.base_opportunity_amount) for o in opps)
	weighted = sum(flt(o.base_opportunity_amount) * flt(o.probability) / 100 for o in opps)
	closing = [o for o in opps if o.expected_closing and ctx.start <= getdate(o.expected_closing) <= ctx.end]

	open_quotes = _quotations(ctx, [["docstatus", "=", 1], ["status", "in", OPEN_QUOTATION]], period=False)
	pending = _quotations(ctx, [["docstatus", "=", 0], ["workflow_state", "like", "Pending%"]], period=False)
	period_quotes = _quotations(ctx, [["docstatus", "<", 2]])
	submitted = [q for q in period_quotes if q.docstatus == 1]
	expiring = _expiring(ctx, open_quotes)

	orders = _sales_orders(ctx, ctx.start, ctx.end)
	booked = sum(o.amount for o in orders)
	last_year = _sales_orders(ctx, add_months(ctx.start, -12), add_months(ctx.end, -12))
	booked_last_year = sum(o.amount for o in last_year)
	target = _target(ctx, ctx.start, ctx.end)

	so_route = route(ctx, "Sales Order", {"docstatus": 1, "transaction_date": ["between", [str(ctx.start), str(ctx.end)]]})
	return {
		"kpis": {
			"open_opportunities": {"count": len(opps), "value": pipeline,
				"route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY]}, opp_names)},
			"open_quotations": {"count": len(open_quotes), "value": sum(flt(q.base_net_total) for q in open_quotes),
				"route": route(ctx, "Quotation", {"docstatus": 1, "status": ["in", OPEN_QUOTATION]}, [q.name for q in open_quotes])},
			"sales_orders": {"count": len(orders), "value": booked, "route": so_route},
			"booked": {"value": booked, "last_year": booked_last_year,
				"change_pct": round((booked - booked_last_year) * 100 / booked_last_year, 1) if booked_last_year else None,
				"route": so_route},
			"revenue": _sales_revenue(ctx),
			"target": {"value": target, "achieved": booked,
				"pct": round(booked * 100 / target, 1) if target else None, "route": so_route},
		},
		"pipeline": {
			**_pipeline(ctx, opps),
			"weighted": weighted,
			"closing_count": len(closing),
			"closing_value": sum(flt(o.base_opportunity_amount) for o in closing),
			"closing_route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY],
				"expected_closing": ["between", [str(ctx.start), str(ctx.end)]]}, [o.name for o in closing]),
		},
		"bookings": _cumulative(ctx, orders),
		"leads": _lead_monitoring(ctx),
		"quotations": {
			"submitted": {"count": len(submitted), "value": sum(flt(q.base_net_total) for q in submitted),
				"route": route(ctx, "Quotation", {"docstatus": 1, "transaction_date": ["between", [str(ctx.start), str(ctx.end)]]},
					[q.name for q in submitted])},
			"pending": {"count": len(pending), "value": sum(flt(q.base_net_total) for q in pending),
				"route": route(ctx, "Quotation", {"docstatus": 0, "workflow_state": ["like", "Pending%"]}, [q.name for q in pending])},
			"expiring": {"count": len(expiring), "value": sum(flt(q.base_net_total) for q in expiring),
				"route": route(ctx, "Quotation", {"docstatus": 1, "status": ["in", OPEN_QUOTATION],
					"valid_till": ["between", [str(ctx.today), str(add_days(ctx.today, EXPIRY_DAYS))]]}, [q.name for q in expiring])},
		},
		"top_opportunities": {"rows": _opportunity_rows(ctx, opps),
			"route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY]}, opp_names)},
		"team": _team(ctx, opps, orders, period_quotes),
		"follow_ups": _follow_ups(ctx),
		"attention": _attention(ctx, opps, pending, expiring),
		"gross_profit": _gross_profit(ctx, period_quotes),
		"lost": _lost(ctx),
		"forecast": _forecast(ctx, opps),
	}


def _lead_monitoring(ctx):
	new = rows(ctx, "Lead", ["status", "creation"], [_period("creation", ctx)])
	converted = [l for l in new if l.status in CONVERTED_LEAD]
	open_leads = rows(ctx, "Lead", ["_assign", "status"], [["status", "not in", OPEN_LEAD_EXCLUDED]])
	unassigned = [l for l in open_leads if not frappe.parse_json(l._assign or "[]")]
	overdue = [a for a in _open_activities(ctx) if a.due < ctx.today]
	created = ["creation", "between", [str(ctx.start), str(ctx.end)]]
	return {
		"new": {"count": len(new), "route": route(ctx, "Lead", {created[0]: created[1:]}, [l.name for l in new])},
		"unassigned": {"count": len(unassigned), "route": route(ctx, "Lead",
			{"status": ["not in", OPEN_LEAD_EXCLUDED], "_assign": ["is", "not set"]}, [l.name for l in unassigned])},
		"overdue_follow_ups": {"count": len(overdue), "route": route(ctx, "Sales Activity", {"status": "Open"}, [a.name for a in overdue])},
		"converted": {"count": len(converted), "pct": round(len(converted) * 100 / len(new), 1) if new else 0.0,
			"route": route(ctx, "Lead", {"status": ["in", CONVERTED_LEAD], created[0]: created[1:]}, [l.name for l in converted])},
	}


def _team(ctx, opps, orders, quotations):
	"""Per Sales Person in scope: target, booked, achievement, opportunities, orders, conversion, GP."""
	try:
		people = forecast.get_forecast(company=ctx.company, from_date=ctx.start, to_date=ctx.end, root=ctx.root)
	except Exception:
		people = []
	scope = ctx.persons if ctx.persons is not None else {p.name for p in people}
	people = [p for p in people if p.name in scope]
	employees = {p.name: p for p in forecast.tree(ctx.root)}
	people = [p for p in people if employees.get(p.name) and employees[p.name].employee]
	if not people:
		return {"rows": [], "route": None}

	names = [p.name for p in people]
	booked = {n: 0.0 for n in names}
	order_count = {n: 0 for n in names}
	order_names = [o.name for o in orders]
	if order_names:
		for r in frappe.get_all("Sales Team", filters={"parenttype": "Sales Order", "parent": ["in", order_names],
				"sales_person": ["in", names]}, fields=["parent", "sales_person", "allocated_percentage"]):
			total = next((flt(o.base_net_total) for o in orders if o.name == r.parent), 0.0)
			booked[r.sales_person] += total * flt(r.allocated_percentage) / 100
			order_count[r.sales_person] += 1
	opp_count = {n: 0 for n in names}
	for o in opps:
		if o.alt_sales_person in opp_count:
			opp_count[o.alt_sales_person] += 1
	won, lost = _conversion(ctx)
	conv = {n: [0, 0] for n in names}
	for o in won:
		if o.alt_sales_person in conv:
			conv[o.alt_sales_person][0] += 1
	for o in lost:
		if o.alt_sales_person in conv:
			conv[o.alt_sales_person][1] += 1
	margins = _margins(ctx, [q for q in quotations if q.docstatus == 1])
	gp = {n: 0.0 for n in names}
	for q in quotations:
		if q.name in margins and q.alt_sales_person in gp:
			gp[q.alt_sales_person] += margins[q.name].profit
	labels = _person_names(names)
	out = []
	for p in people:
		row = {
			"sales_person": p.name,
			"label": labels.get(p.name) or p.name,
			"indent": p.indent,
			"is_group": p.is_group,
			"target": flt(p.target),
			"booked": booked[p.name],
			"achievement_pct": round(booked[p.name] * 100 / flt(p.target), 1) if flt(p.target) else None,
			"opportunities": opp_count[p.name],
			"orders": order_count[p.name],
			"conversion_pct": _rate(*conv[p.name]),
			"route": ["List", "Opportunity", {"alt_sales_person": p.name, "status": ["in", OPEN_OPPORTUNITY]}],
		}
		if ctx.margin:
			row["gross_profit"] = gp[p.name]
		out.append(row)
	return {"rows": out, "route": ["query-report", "Sales Forecast"] if frappe.db.exists("Report", "Sales Forecast") else None}


def _follow_ups(ctx):
	limit = add_days(ctx.today, FOLLOW_UP_DAYS)
	acts = [a for a in _open_activities(ctx) if ctx.today <= a.due <= getdate(limit)]
	acts.sort(key=lambda a: (a.due, str(a.activity_date or "")))
	owners = _full_names(a.activity_owner for a in acts[:ROW_LIMIT])
	return {
		"rows": [_activity_row(a, owners, ctx) for a in acts[:ROW_LIMIT]],
		"total": len(acts),
		"route": route(ctx, "Sales Activity", {"status": "Open"}, [a.name for a in acts]),
	}


def _attention(ctx, opps, pending, expiring):
	stale_before = add_days(ctx.today, -STAGNANT_DAYS)
	stagnant = [o for o in opps if getdate(o.modified) < getdate(stale_before)]
	overdue_close = [o for o in opps if o.expected_closing and getdate(o.expected_closing) < ctx.today]
	overdue_acts = [a for a in _open_activities(ctx) if a.due < ctx.today and a.reference_doctype == "Opportunity"]
	opp_overdue_acts = sorted({a.reference_name for a in overdue_acts} & {o.name for o in opps})

	issues = {}
	for o in overdue_close:
		issues.setdefault(o.name, (o, []))[1].append(
			_("Close date passed {0} days ago").format(date_diff(ctx.today, o.expected_closing)))
	for o in stagnant:
		issues.setdefault(o.name, (o, []))[1].append(_("No update for {0} days").format(date_diff(ctx.today, o.modified)))
	flagged = sorted(issues.values(), key=lambda x: -flt(x[0].base_opportunity_amount))
	rows_ = _opportunity_rows(ctx, [o for o, _i in flagged])
	for r, (_o, why) in zip(rows_, flagged):
		r["issue"] = "; ".join(why)
	open_filter = {"status": ["in", OPEN_OPPORTUNITY]}
	return {
		"counts": [
			{"key": "pending_approval", "label": "Quotations pending approval", "count": len(pending),
				"route": route(ctx, "Quotation", {"docstatus": 0, "workflow_state": ["like", "Pending%"]}, [q.name for q in pending])},
			{"key": "overdue_activities", "label": "Deals with overdue activities", "count": len(opp_overdue_acts),
				"route": route(ctx, "Opportunity", dict(open_filter, name=["in", opp_overdue_acts or [NONE]]), opp_overdue_acts)},
			{"key": "expiring", "label": "Quotations valid only the next 7 days", "count": len(expiring),
				"route": route(ctx, "Quotation", {"docstatus": 1, "status": ["in", OPEN_QUOTATION],
					"valid_till": ["between", [str(ctx.today), str(add_days(ctx.today, EXPIRY_DAYS))]]}, [q.name for q in expiring])},
			{"key": "stagnant", "label": f"Inactive deals (> {STAGNANT_DAYS} days)", "count": len(stagnant),
				"route": route(ctx, "Opportunity", dict(open_filter, modified=["<", str(stale_before)]), [o.name for o in stagnant])},
			{"key": "overdue_closure", "label": "Deals past their closing date", "count": len(overdue_close),
				"route": route(ctx, "Opportunity", dict(open_filter, expected_closing=["<", str(ctx.today)]), [o.name for o in overdue_close])},
		],
		"rows": rows_,
	}


def _gross_profit(ctx, quotations):
	if not ctx.margin:
		return None
	quotes = [q for q in quotations if q.docstatus < 2]
	margins = _margins(ctx, quotes)
	with_margin = [q for q in quotes if q.name in margins]
	value = sum(flt(q.base_net_total) for q in with_margin)
	profit = sum(margins[q.name].profit for q in with_margin)
	low = sorted((q for q in with_margin if margins[q.name].pct < LOW_MARGIN_PCT), key=lambda q: margins[q.name].pct)
	return {
		"quoted_value": value,
		"estimated_profit": profit,
		"margin_pct": round(profit * 100 / value, 1) if value else None,
		"quotations": len(with_margin),
		"low_margin_threshold": LOW_MARGIN_PCT,
		"low_margin_count": len(low),
		"low_margin": [
			{
				"name": q.name,
				"customer": _party(q),
				"value": flt(q.base_net_total),
				"profit": margins[q.name].profit,
				"margin_pct": margins[q.name].pct,
				"route": ["Form", "Quotation", q.name],
			}
			for q in low[:ROW_LIMIT]
		],
		"route": route(ctx, "Quotation", {"transaction_date": ["between", [str(ctx.start), str(ctx.end)]],
			"alt_estimation": ["is", "set"]}, [q.name for q in with_margin]),
	}


def _lost(ctx):
	_won, lost = _conversion(ctx)
	reasons = {}
	if lost:
		detail = frappe.get_all("Opportunity Lost Reason Detail", filters={"parenttype": "Opportunity",
			"parent": ["in", [o.name for o in lost]]}, fields=["parent", "lost_reason"])
		by_opp = {}
		for d in detail:
			by_opp.setdefault(d.parent, []).append(d.lost_reason)
		for o in lost:
			for reason in by_opp.get(o.name) or [_("Not specified")]:
				r = reasons.setdefault(reason, {"reason": reason, "count": 0, "value": 0.0})
				r["count"] += 1
				r["value"] += flt(o.base_opportunity_amount)
	return {
		"count": len(lost),
		"value": sum(flt(o.base_opportunity_amount) for o in lost),
		"reasons": sorted(reasons.values(), key=lambda r: (-r["value"], -r["count"]))[:6],
		"route": route(ctx, "Opportunity", {"status": "Lost"}, [o.name for o in lost]),
	}


def _forecast(ctx, opps):
	first = getdate(get_first_day(ctx.today))
	out = []
	for i in range(FORECAST_MONTHS):
		start = getdate(add_months(first, i))
		end = getdate(get_last_day(start))
		deals = [o for o in opps if o.expected_closing and start <= getdate(o.expected_closing) <= end]
		out.append({
			"month": str(start),
			"count": len(deals),
			"value": sum(flt(o.base_opportunity_amount) for o in deals),
			"weighted": sum(flt(o.base_opportunity_amount) * flt(o.probability) / 100 for o in deals),
			"route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY],
				"expected_closing": ["between", [str(start), str(end)]]}, [o.name for o in deals]),
		})
	return out


# ====================================================================== My Sales Dashboard
def _executive(ctx):
	opps = _open_opportunities(ctx)
	pipeline = sum(flt(o.base_opportunity_amount) for o in opps)
	period_quotes = _quotations(ctx, [["docstatus", "<", 2]])
	open_quotes = _quotations(ctx, [["docstatus", "=", 1], ["status", "in", OPEN_QUOTATION]], period=False)
	expiring = _expiring(ctx, open_quotes)
	orders = _sales_orders(ctx, ctx.start, ctx.end)
	booked = sum(o.amount for o in orders)
	target = _target(ctx, ctx.start, ctx.end)
	month_start, month_end = getdate(get_first_day(ctx.today)), getdate(get_last_day(ctx.today))
	month_orders = _sales_orders(ctx, month_start, month_end)
	month_booked = sum(o.amount for o in month_orders)
	month_target = _target(ctx, month_start, month_end)

	leads = rows(ctx, "Lead", ["status", "qualification_status", "creation", "_assign"], [["status", "not in", OPEN_LEAD_EXCLUDED]])
	new_leads = [l for l in leads if ctx.start <= getdate(l.creation) <= ctx.end]
	awaiting = [l for l in leads if l.qualification_status in AWAITING_QUALIFICATION]
	assigned = [l for l in leads if ctx.user in frappe.parse_json(l._assign or "[]")]

	acts = _open_activities(ctx)
	owners = _full_names(a.activity_owner for a in acts)
	today_acts = [a for a in acts if a.due == ctx.today]
	overdue = sorted((a for a in acts if a.due < ctx.today), key=lambda a: a.due)
	upcoming = [a for a in acts if ctx.today < a.due <= getdate(add_days(ctx.today, FOLLOW_UP_DAYS))]
	closing_by = getdate(add_days(ctx.today, CLOSING_DAYS))
	closing = sorted((o for o in opps if o.expected_closing and ctx.today <= getdate(o.expected_closing) <= closing_by),
		key=lambda o: o.expected_closing)

	won, lost = _conversion(ctx)
	so_route = route(ctx, "Sales Order", {"docstatus": 1, "transaction_date": ["between", [str(ctx.start), str(ctx.end)]]},
		[o.name for o in orders])
	act_names = lambda items: [a.name for a in items]  # noqa: E731
	return {
		"kpis": {
			"revenue": _sales_revenue(ctx),
			"target": {"value": target, "month_value": month_target, "remaining": max(target - booked, 0.0), "route": so_route},
			"confirmed": {"value": booked, "pct": round(booked * 100 / target, 1) if target else None, "count": len(orders), "route": so_route},
			"pipeline": {"value": pipeline, "count": len(opps),
				"route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY]}, [o.name for o in opps])},
			"open_quotations": {"count": len(open_quotes), "value": sum(flt(q.base_net_total) for q in open_quotes),
				"route": route(ctx, "Quotation", {"docstatus": 1, "status": ["in", OPEN_QUOTATION]}, [q.name for q in open_quotes])},
			"leads": {"count": len(leads), "route": route(ctx, "Lead", {"status": ["not in", OPEN_LEAD_EXCLUDED]}, [l.name for l in leads])},
			"follow_ups": {"count": len(today_acts) + len(overdue), "today": len(today_acts), "overdue": len(overdue),
				"route": route(ctx, "Sales Activity", {"status": "Open"}, act_names(today_acts + overdue))},
		},
		"target": {
			"annual": target, "achieved": booked, "remaining": max(target - booked, 0.0),
			"pct": round(booked * 100 / target, 1) if target else None,
			"month_target": month_target, "month_achieved": month_booked,
			"month_pct": round(month_booked * 100 / month_target, 1) if month_target else None,
		},
		"leads": {
			"assigned": {"count": len(assigned), "route": route(ctx, "Lead", {}, [l.name for l in assigned])},
			"new": {"count": len(new_leads), "route": route(ctx, "Lead", {}, [l.name for l in new_leads])},
			"awaiting": {"count": len(awaiting), "route": route(ctx, "Lead", {}, [l.name for l in awaiting])},
		},
		"pipeline": _pipeline(ctx, opps),
		"opportunities": {"rows": _opportunity_rows(ctx, opps),
			"route": route(ctx, "Opportunity", {"status": ["in", OPEN_OPPORTUNITY]}, [o.name for o in opps])},
		"quotations": _my_quotations(ctx, period_quotes, expiring),
		"today": {"rows": [_activity_row(a, owners, ctx) for a in today_acts[:ROW_LIMIT]], "total": len(today_acts),
			"route": route(ctx, "Sales Activity", {}, act_names(today_acts))},
		"overdue": {"rows": [_activity_row(a, owners, ctx) for a in overdue[:ROW_LIMIT]], "total": len(overdue),
			"route": route(ctx, "Sales Activity", {}, act_names(overdue))},
		"expiring": {
			"rows": [{"name": q.name, "customer": _party(q), "value": flt(q.base_net_total), "valid_till": str(q.valid_till),
				"days_left": date_diff(q.valid_till, ctx.today), "route": ["Form", "Quotation", q.name]} for q in expiring[:ROW_LIMIT]],
			"total": len(expiring),
			"route": route(ctx, "Quotation", {}, [q.name for q in expiring]),
		},
		"closing": {"rows": _opportunity_rows(ctx, closing), "total": len(closing),
			"value": sum(flt(o.base_opportunity_amount) for o in closing),
			"route": route(ctx, "Opportunity", {}, [o.name for o in closing])},
		"performance": {"months": _cumulative(ctx, orders), "conversion_pct": _rate(len(won), len(lost)),
			"won": len(won), "lost": len(lost)},
		"upcoming": {"rows": [_activity_row(a, owners, ctx) for a in upcoming[:ROW_LIMIT]], "total": len(upcoming),
			"route": route(ctx, "Sales Activity", {}, act_names(upcoming))},
		"notifications": {"rows": _notifications(ctx), "route": ["List", "Notification Log", {"for_user": ctx.user}]},
		"quick_actions": _quick_actions(),
	}


def _my_quotations(ctx, quotes, expiring):
	groups = OrderedDict(
		[
			("preparation", {"label": "Under Preparation", "names": []}),
			("pending", {"label": "Pending Approval", "names": []}),
			("submitted", {"label": "Submitted", "names": []}),
			("accepted", {"label": "Accepted", "names": []}),
			("rejected", {"label": "Rejected / Lost", "names": []}),
		]
	)
	for q in quotes:
		state = str(q.workflow_state or "")
		if q.status in ORDERED_QUOTATION or state == "Client Approved":
			key = "accepted"
		elif q.status == "Lost" or state in ("Rejected", "Lost"):
			key = "rejected"
		elif _pending_approval(q):
			key = "pending"
		elif q.docstatus == 1:
			key = "submitted"
		else:
			key = "preparation"
		groups[key]["names"].append(q.name)
	out = []
	for key, g in groups.items():
		out.append({"key": key, "label": g["label"], "count": len(g["names"]), "route": route(ctx, "Quotation", {}, g["names"])})
	return {"total": len(quotes), "groups": out, "expiring": len(expiring),
		"route": route(ctx, "Quotation", {}, [q.name for q in quotes])}


def _quick_actions():
	actions = [
		("lead", "Create Lead", "Lead", {}),
		("opportunity", "Create Deal", "Opportunity", {}),
		("quotation", "Create Quotation", "Quotation", {}),
		("meeting", "Schedule Meeting", "Sales Activity", {"activity_type": "Meeting"}),
		("call", "Log Customer Call", "Sales Activity", {"activity_type": "Call"}),
	]
	return [
		{"key": key, "label": label, "doctype": doctype, "values": values}
		for key, label, doctype, values in actions
		if frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, "create")
	]


# ====================================================================== options / currency
def _options(ctx):
	people = forecast.tree(ctx.root) if ctx.manager else ([frappe._dict(name=ctx.my_person, indent=0)] if ctx.my_person else [])
	labels = _person_names(p.name for p in people)
	return {
		"companies": [{"value": c, "label": c} for c in frappe.get_all("Company", pluck="name", order_by="name asc")],
		"branches": [{"value": b, "label": b} for b in frappe.get_all("Branch", pluck="name", order_by="name asc")]
		if frappe.db.exists("DocType", "Branch") else [],
		"sales_persons": [{"value": p.name, "label": labels.get(p.name) or p.name, "indent": p.get("indent") or 0} for p in people],
		"territories": [{"value": t, "label": t} for t in frappe.get_all("Territory", pluck="name", order_by="lft asc")],
		"periods": [{"value": k, "label": v} for k, v in PERIODS.items()],
	}


def _currency(company):
	company = company or frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
		"Global Defaults", "default_company")
	code = forecast.company_currency(company)
	return {"code": code, "symbol": frappe.db.get_value("Currency", code, "symbol") if code else ""}
