"""Data for the CRM Sales Dashboard (CrmSalesDashboard.vue in alantech_branding), the Home of the
Sales & CRM sidebar (ClickUp 14yr2e597br).

One response feeds the whole page: filter options (Lead Owner, Lead Source), KPI cards, the
My Open Tasks / My Meetings / Today's Leads / My Deals Closing tables, open deals by sales stage,
and the list routes every card and "View All" opens.

Whose figures: the Lead Owner picked in the filter; with "All Owners", Sales Managers (and System
Managers) see everyone's, anyone else sees their own. Deals are Opportunities (status Open,
Replied or Quotation); a deal is "untouched" while no Sales Activity refers to it.

Rows are read with frappe.get_list so user permissions apply; a table the user may not read is
returned as `unavailable` instead of failing the page.
"""

import frappe
from frappe.utils import add_days, fmt_money, get_first_day, get_last_day, getdate, strip_html_tags, today

MANAGER_ROLES = {"Sales Manager", "System Manager"}
OPEN_DEAL = ["Open", "Replied", "Quotation"]
# ToDos about these count as CRM tasks
CRM_DOCTYPES = ["Lead", "Opportunity", "Customer", "Quotation", "Sales Activity", "Contact", "Prospect"]
ROW_LIMIT = 5  # rows per table card


@frappe.whitelist()
def get_crm_dashboard(lead_owner=None, lead_source=None, from_date=None, to_date=None):
	today_ = getdate(today())
	start = getdate(from_date) if from_date else get_first_day(today_)
	end = getdate(to_date) if to_date else get_last_day(today_)
	if start > end:
		start, end = end, start

	owner = lead_owner or (None if MANAGER_ROLES & set(frappe.get_roles()) else frappe.session.user)
	ctx = frappe._dict(owner=owner, source=lead_source or None, start=start, end=end, today=today_)

	open_deals = _open_deals(ctx)
	untouched = _untouched(open_deals)
	routes = _routes(ctx, untouched)
	return {
		"period": {"from_date": str(start), "to_date": str(end)},
		"options": _options(),
		"kpis": {
			"open_deals": len(open_deals),
			"untouched_deals": len(untouched),
			"calls_today": _count("Sales Activity", _calls_today(ctx)),
			"leads": _count("Lead", _leads_filters(ctx, start, end)),
		},
		"tasks": _tasks(ctx),
		"meetings": _meetings(ctx),
		"todays_leads": _todays_leads(ctx),
		"closing": _closing(ctx),
		"pipeline": _pipeline(open_deals),
		"routes": routes,
	}


# ---------------------------------------------------------------- helpers
def _can(doctype):
	return frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, "read")


def _count(doctype, filters):
	if not _can(doctype):
		return 0
	return len(frappe.get_list(doctype, filters=filters, pluck="name"))


def _table(doctype, filters, fields, order_by, row):
	"""{total, rows} of the first ROW_LIMIT records, or {unavailable} without read access."""
	if not _can(doctype):
		return {"total": 0, "rows": [], "unavailable": True}
	names = frappe.get_list(doctype, filters=filters, pluck="name", order_by=order_by)
	docs = frappe.get_list(doctype, filters={"name": ["in", names[:ROW_LIMIT]]}, fields=fields, order_by=order_by) if names else []
	return {"total": len(names), "rows": [row(d) for d in docs]}


def _between(start, end):
	return ["between", [str(start), str(end)]]


def _user_name(user):
	return frappe.utils.get_fullname(user) if user else ""


def _contact_of(doctype, name):
	"""Who the record is with, for the Contact Name column."""
	if not (doctype and name and frappe.db.exists(doctype, name)):
		return ""
	field = {
		"Lead": "lead_name",
		"Opportunity": "contact_display",
		"Quotation": "contact_display",
		"Sales Activity": "contact_person",
		"Customer": "customer_name",
		"Contact": "full_name",
	}.get(doctype)
	return (frappe.db.get_value(doctype, name, field) if field else "") or ""


def _related(doctype, name):
	if not (doctype and name):
		return {"related": "", "related_route": None, "contact": ""}
	return {
		"related": f"{doctype}: {name}",
		"related_route": ["Form", doctype, name],
		"contact": _contact_of(doctype, name),
	}


# ---------------------------------------------------------------- filters
def _deal_filters(ctx):
	f = {"status": ["in", OPEN_DEAL]}
	if ctx.owner:
		f["opportunity_owner"] = ctx.owner
	if ctx.source:
		f["utm_source"] = ctx.source
	return f


def _leads_filters(ctx, start, end):
	f = {"creation": _between(start, add_days(end, 1))}
	if ctx.owner:
		f["lead_owner"] = ctx.owner
	if ctx.source:
		f["utm_source"] = ctx.source
	return f


def _calls_today(ctx):
	f = {"activity_type": "Call", "activity_date": _between(ctx.today, add_days(ctx.today, 1))}
	if ctx.owner:
		f["activity_owner"] = ctx.owner
	return f


# ---------------------------------------------------------------- sections
def _open_deals(ctx):
	if not _can("Opportunity"):
		return []
	return frappe.get_list("Opportunity", filters=_deal_filters(ctx), fields=["name", "sales_stage"])


def _untouched(open_deals):
	"""Open deals no Sales Activity refers to."""
	names = [d.name for d in open_deals]
	if not names or not frappe.db.exists("DocType", "Sales Activity"):
		return names
	touched = set(frappe.get_all(
		"Sales Activity",
		filters={"reference_doctype": "Opportunity", "reference_name": ["in", names]},
		pluck="reference_name",
	))
	return [n for n in names if n not in touched]


def _tasks(ctx):
	f = {"status": "Open", "reference_type": ["in", CRM_DOCTYPES]}
	if ctx.owner:
		f["allocated_to"] = ctx.owner

	def row(d):
		return {
			"id": d.name,
			"subject": (strip_html_tags(d.description or "").strip()[:140]) or d.name,
			"due": str(d.date) if d.date else "",
			"status": d.status,
			"priority": d.priority,
			**_related(d.reference_type, d.reference_name),
		}

	return _table("ToDo", f, ["name", "description", "date", "status", "priority", "reference_type", "reference_name"],
		"date asc, modified desc", row)


def _meetings(ctx):
	f = {"starts_on": _between(ctx.start, add_days(ctx.end, 1)), "status": ["!=", "Cancelled"]}
	if ctx.owner:
		f["owner"] = ctx.owner
	links = {}

	def row(d):
		ref = links.get(d.name) or {}
		return {
			"id": d.name,
			"title": d.subject,
			"from": str(d.starts_on) if d.starts_on else "",
			"to": str(d.ends_on) if d.ends_on else "",
			**_related(ref.get("reference_doctype"), ref.get("reference_name")),
		}

	if frappe.db.exists("DocType", "Sales Activity"):
		# meetings logged as Sales Activities carry the deal / lead they are about
		for a in frappe.get_all("Sales Activity", filters={"event": ["is", "set"]},
				fields=["event", "reference_doctype", "reference_name"]):
			links[a.event] = a
	return _table("Event", f, ["name", "subject", "starts_on", "ends_on"], "starts_on asc", row)


def _todays_leads(ctx):
	def row(d):
		return {
			"id": d.name,
			"name": d.lead_name or d.name,
			"company": d.company_name or "",
			"email": d.email_id or "",
			"phone": d.mobile_no or d.phone or "",
			"source": d.utm_source or "",
			"owner": _user_name(d.lead_owner),
		}

	return _table("Lead", _leads_filters(ctx, ctx.today, ctx.today),
		["name", "lead_name", "company_name", "email_id", "mobile_no", "phone", "utm_source", "lead_owner"],
		"creation desc", row)


def _closing(ctx):
	f = {**_deal_filters(ctx), "expected_closing": _between(ctx.start, ctx.end)}
	currency = frappe.defaults.get_global_default("currency")

	def row(d):
		return {
			"id": d.name,
			"name": d.title or d.customer_name or d.party_name or d.name,
			"amount": fmt_money(d.base_opportunity_amount or 0, currency=currency),
			"stage": d.sales_stage or "",
			"closing": str(d.expected_closing) if d.expected_closing else "",
			"account": d.customer_name or d.party_name or "",
			"contact": d.contact_display or "",
			"owner": _user_name(d.opportunity_owner),
		}

	return _table("Opportunity", f,
		["name", "title", "customer_name", "party_name", "base_opportunity_amount", "sales_stage",
		 "expected_closing", "contact_display", "opportunity_owner"],
		"expected_closing asc", row)


def _pipeline(open_deals):
	"""Open deals per sales stage, largest first."""
	counts = {}
	for d in open_deals:
		stage = d.sales_stage or "Not Set"
		counts[stage] = counts.get(stage, 0) + 1
	return [{"name": k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]


def _options():
	owners = set()
	if _can("Lead"):
		owners.update(frappe.get_list("Lead", filters={"lead_owner": ["is", "set"]}, pluck="lead_owner", distinct=True))
	if _can("Opportunity"):
		owners.update(frappe.get_list("Opportunity", filters={"opportunity_owner": ["is", "set"]},
			pluck="opportunity_owner", distinct=True))
	sources = frappe.get_all("UTM Source", pluck="name", order_by="name asc") if frappe.db.exists("DocType", "UTM Source") else []
	return {
		"owners": sorted(({"value": u, "label": _user_name(u)} for u in owners if u), key=lambda o: o["label"].lower()),
		"sources": [{"value": s, "label": s} for s in sources],
	}


def _routes(ctx, untouched):
	deals = _deal_filters(ctx)
	todo = {"status": "Open", "reference_type": ["in", CRM_DOCTYPES]}
	meetings = {"starts_on": _between(ctx.start, ctx.end)}
	if ctx.owner:
		todo["allocated_to"] = ctx.owner
		meetings["owner"] = ctx.owner
	return {
		"open_deals": ["List", "Opportunity", deals],
		"untouched_deals": ["List", "Opportunity", {**deals, "name": ["in", untouched or [""]]}],
		"calls_today": ["List", "Sales Activity", _calls_today(ctx)],
		"leads": ["List", "Lead", _leads_filters(ctx, ctx.start, ctx.end)],
		"tasks": ["List", "ToDo", todo],
		"meetings": ["List", "Event", meetings],
		"todays_leads": ["List", "Lead", _leads_filters(ctx, ctx.today, ctx.today)],
		"closing": ["List", "Opportunity", {**deals, "expected_closing": _between(ctx.start, ctx.end)}],
		"pipeline": ["query-report", "Sales Pipeline Analytics"],
	}
