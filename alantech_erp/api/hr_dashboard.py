"""Data for the HR Manager Dashboard (HrManagerDashboard.vue in alantech_branding).

One response feeds the whole page: filter options, KPI cards, headcount, gender,
leave / absentee / document tables, pending approvals, holidays, metrics and the
list routes (with filters) that every card and "View All" button opens.

Rows are read with frappe.get_list so user permissions apply, and counted/summed in
Python: v16 rejects raw SQL functions such as count(name) in `fields`.
"""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, get_first_day, get_last_day, getdate,strip_html_tags, today

ALLOWED_ROLES = ["HR Manager", "HR User", "System Manager"]

ABSENT_LOOKBACK_DAYS = 7  # Absent in the last N days (today included), no leave covering it
EXPIRY_WINDOW_DAYS = 30  # "expiring within 1 month"
ROW_LIMIT = 4  # rows shown per table card
HEADCOUNT_TOP = 5  # departments shown in the donut, the rest become "Others"
HOLIDAY_LIMIT = 5

# Custom employee document doctype. CONFIRM these four names against your doctype.
EMP_DOC = {
	"doctype": "Document",
	"employee": "employee",
	"document": "document_type",
	"expiry": "expiry_date",
}
# Rejected documents don't count towards expiring / expired
EMP_DOC_EXTRA = {"approval_status": ["!=", "Rejected"]}

# Pending approvals. Rows whose doctype does not exist on the site are skipped.
APPROVALS = [
	{"label": "Leave Applications", "doctype": "Leave Application", "icon": "calendar", "filters": {"docstatus": 0, "status": "Open"}},
	{"label": "Expense Claims", "doctype": "Expense Claim", "icon": "receipt", "filters": {"docstatus": 0, "approval_status": "Draft"}},
	{"label": "Attendance Regularization", "doctype": "Attendance Request", "icon": "clock", "filters": {"docstatus": 0}},
	{"label": "Overtime Requests", "doctype": "Overtime Log", "icon": "timer", "filters": {"docstatus": 0}},
  {"label": "Employee Documents", "doctype": EMP_DOC["doctype"], "icon": "doc", "filters": {"approval_status": "Pending Approval"}},]


@frappe.whitelist()
def get_hr_dashboard(branch=None, department=None, from_date=None, to_date=None):
	frappe.only_for(ALLOWED_ROLES)

	today_ = getdate(today())
	start = getdate(from_date) if from_date else get_first_day(today_)
	end = getdate(to_date) if to_date else get_last_day(today_)

	ctx = _context(branch, department, start, end, today_)

	leaves = _leaves_today(ctx)
	absent = _unexplained_absentees(ctx.active_ids, today_)
	expiring = _documents(ctx, expired=False)
	expired = _documents(ctx, expired=True)

	return {
		"period": {"from_date": str(start), "to_date": str(end)},
		"options": _get_filter_options(),
		"kpis": _get_kpis(ctx, leaves, absent, expiring, expired),
		"headcount": _headcount(ctx),
		"gender": _gender(ctx),
		"on_leave": _on_leave_rows(ctx, leaves),
		"absentees": _absentee_rows(ctx, absent),
		"expiring": expiring,
		"expired": expired,
		"approvals": _approvals(ctx),
		"holidays": _holidays(ctx),
		"metrics": _metrics(ctx),
		"routes": _routes(ctx, absent),
		"currency": _currency(),
	}

# ------------------------------------------currency
def _currency():
	company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
	code = frappe.get_cached_value("Company", company, "default_currency") if company else None
	return {"code": code, "symbol": frappe.db.get_value("Currency", code, "symbol") if code else ""}
# ---------------------------------------------------------------- context

def _context(branch, department, start, end, today_):
	employees = _get_employees(branch, department)
	return frappe._dict(
		branch=branch,
		department=department,
		filtered=bool(branch or department),
		start=start,
		end=end,
		today=today_,
		employees=employees,
		emp={e.name: e for e in employees},
		current=[e for e in employees if e.status != "Left"],
		all_ids=[e.name for e in employees],
		active_ids=[e.name for e in employees if e.status == "Active"],
		current_ids=[e.name for e in employees if e.status != "Left"],
		dept_names=_department_names(),
	)


def _get_filter_options():
	branches = frappe.get_list("Branch", pluck="name", order_by="name asc", limit_page_length=0)
	departments = frappe.get_list(
		"Department",
		filters={"is_group": 0, "disabled": 0},
		fields=["name", "department_name"],
		order_by="department_name asc",
		limit_page_length=0,
	)
	return {
		"branches": [{"value": b, "label": b} for b in branches],
		"departments": [{"value": d.name, "label": d.department_name or d.name} for d in departments],
	}


def _department_names():
	rows = frappe.get_list("Department", fields=["name", "department_name"], limit_page_length=0)
	return {d.name: d.department_name or d.name for d in rows}


def _get_employees(branch, department):
	filters = {}
	if branch:
		filters["branch"] = branch
	if department:
		filters["department"] = department

	return frappe.get_list(
		"Employee",
		filters=filters,
		fields=["name", "employee_name", "status", "department", "gender", "date_of_joining", "relieving_date"],
		limit_page_length=0,
	)


def _dept(ctx, employee):
	e = ctx.emp.get(employee)
	return (ctx.dept_names.get(e.department) or e.department or "") if e else ""


def _name(ctx, employee):
	e = ctx.emp.get(employee)
	return (e.employee_name or e.name) if e else employee


def _scope(ctx, ids):
	"""Employee filter for list routes: only when the card covers fewer employees than are visible."""
	if ctx.filtered or len(ids) < len(ctx.all_ids):
		return {"employee": ["in", ids or [""]]}
	return {}


def _exists(doctype):
	return bool(frappe.db.exists("DocType", doctype))


# ---------------------------------------------------------------- KPIs

def _get_kpis(ctx, leaves, absent, expiring, expired):
	# net headcount change inside the period: joined minus left
	joined = sum(1 for e in ctx.employees if e.date_of_joining and ctx.start <= getdate(e.date_of_joining) <= ctx.end)
	left = sum(
		1
		for e in ctx.employees
		if e.status == "Left" and e.relieving_date and ctx.start <= getdate(e.relieving_date) <= ctx.end
	)
	change = joined - left
	before = len(ctx.current) - change

	return {
		"total": len(ctx.current),
		"total_change": change,
		"total_change_pct": round(abs(change) / before * 100, 1) if before > 0 else 0,
		"active": len(ctx.active_ids),
		"on_leave": len({lv.employee for lv in leaves}),
		"absentees": len(absent),
		"expiring": expiring["total"],
		"expired": expired["total"],
	}


def _leaves_today(ctx):
	"""Approved leave applications covering today, for active employees."""
	if not ctx.active_ids:
		return []
	return frappe.get_list(
		"Leave Application",
		filters={
			"employee": ["in", ctx.active_ids],
			"docstatus": 1,
			"status": "Approved",
			"from_date": ["<=", str(ctx.today)],
			"to_date": [">=", str(ctx.today)],
		},
		fields=["employee", "leave_type", "from_date", "to_date"],
		order_by="from_date asc",
		limit_page_length=0,
	)


def _unexplained_absentees(employee_ids, today_):
	"""{employee: [absent dates]} for Absent days with no leave application."""
	if not employee_ids:
		return {}

	since = add_days(today_, -(ABSENT_LOOKBACK_DAYS - 1))
	absent = frappe.get_list(
		"Attendance",
		filters={
			"employee": ["in", employee_ids],
			"status": "Absent",
			"docstatus": 1,
			"attendance_date": ["between", [str(since), str(today_)]],
		},
		fields=["employee", "attendance_date"],
		limit_page_length=0,
	)
	if not absent:
		return {}

	# any open or approved leave application counts as "leave applied"
	leaves = frappe.get_list(
		"Leave Application",
		filters={
			"employee": ["in", list({a.employee for a in absent})],
			"docstatus": ["<", 2],
			"status": ["in", ["Open", "Approved"]],
			"from_date": ["<=", str(today_)],
			"to_date": [">=", str(since)],
		},
		fields=["employee", "from_date", "to_date"],
		limit_page_length=0,
	)
	leaves_by_employee = {}
	for lv in leaves:
		leaves_by_employee.setdefault(lv.employee, []).append((getdate(lv.from_date), getdate(lv.to_date)))

	result = {}
	for a in absent:
		day = getdate(a.attendance_date)
		if any(f <= day <= t for f, t in leaves_by_employee.get(a.employee, [])):
			continue
		result.setdefault(a.employee, []).append(day)
	return result


# ---------------------------------------------------------------- headcount / gender

def _headcount(ctx):
	counts = {}
	for e in ctx.current:
		label = ctx.dept_names.get(e.department) or e.department or _("Not Set")
		counts[label] = counts.get(label, 0) + 1

	rows = sorted(counts.items(), key=lambda r: -r[1])
	out = [{"name": label, "count": c, "is_other": False} for label, c in rows[:HEADCOUNT_TOP]]
	rest = rows[HEADCOUNT_TOP:]
	if rest:
		out.append({"name": _("Others"), "count": sum(c for label, c in rest), "is_other": True})
	return out


def _gender(ctx):
	counts = {}
	for e in ctx.current:
		g = e.gender or _("Not Set")
		counts[g] = counts.get(g, 0) + 1
	total = len(ctx.current) or 1
	return [
		{"label": g, "count": c, "pct": round(c / total * 100, 1)}
		for g, c in sorted(counts.items(), key=lambda r: -r[1])
	]


# ---------------------------------------------------------------- tables

def _on_leave_rows(ctx, leaves):
	seen, rows = set(), []
	for lv in leaves:
		if lv.employee in seen:
			continue
		seen.add(lv.employee)
		rows.append(
			{
				"id": lv.employee,
				"name": _name(ctx, lv.employee),
				"dept": _dept(ctx, lv.employee),
				"type": lv.leave_type,
				"from_date": str(lv.from_date),
				"to_date": str(lv.to_date),
			}
		)
	return {"total": len(rows), "rows": rows[:ROW_LIMIT]}


def _absentee_rows(ctx, absent):
	rows = [
		{
			"id": emp,
			"name": _name(ctx, emp),
			"dept": _dept(ctx, emp),
			"last": str(max(days)),
			"days": len(days),
		}
		for emp, days in absent.items()
	]
	rows.sort(key=lambda r: (-r["days"], r["last"]))
	return {"total": len(rows), "rows": rows[:ROW_LIMIT]}


def _documents(ctx, expired):
	if not _exists(EMP_DOC["doctype"]) or not ctx.current_ids:
		return {"total": 0, "rows": []}

	f = EMP_DOC
	if expired:
		expiry_filter = ["<", str(ctx.today)]
	else:
		expiry_filter = ["between", [str(ctx.today), str(add_days(ctx.today, EXPIRY_WINDOW_DAYS))]]

	docs = frappe.get_list(
		f["doctype"],
		filters={f["employee"]: ["in", ctx.current_ids], f["expiry"]: expiry_filter, **EMP_DOC_EXTRA},
		fields=["name", f["employee"], f["document"], f["expiry"]],
		order_by=f"{f['expiry']} {'desc' if expired else 'asc'}",
		limit_page_length=0,
	)
	rows = []
	for d in docs[:ROW_LIMIT]:
		emp, expiry = d[f["employee"]], getdate(d[f["expiry"]])
		rows.append(
			{
				"id": emp,
				"name": _name(ctx, emp),
				"doc": d[f["document"]],
				"date": str(expiry),
				"days": date_diff(expiry, ctx.today),
			}
		)
	return {"total": len(docs), "rows": rows}


def _approvals(ctx):
	out = []
	for a in APPROVALS:
		if not _exists(a["doctype"]):
			continue
		filters = dict(a["filters"])
		has_employee = frappe.get_meta(a["doctype"]).has_field("employee")
		if has_employee:
			filters["employee"] = ["in", ctx.all_ids or [""]]
		count = len(frappe.get_list(a["doctype"], filters=filters, pluck="name", limit_page_length=0))
		route_filters = dict(a["filters"])
		if has_employee:
			route_filters.update(_scope(ctx, ctx.all_ids))
		out.append(
			{
				"label": a["label"],
				"count": count,
				"icon": a["icon"],
				"route": ["List", a["doctype"], route_filters],
			}
		)
	return out


SHOW_WEEKLY_OFFS = False  # True to include Sundays / Saturdays
# None = combine every Holiday List that hasn't ended yet.
# Or name the lists to combine, e.g. ["Alantech Holidays 2026", "Kerala Holidays 2026"]
HOLIDAY_LISTS = None


def _holiday_lists():
	if HOLIDAY_LISTS:
		return HOLIDAY_LISTS
	return frappe.get_list(
		"Holiday List",
		filters={"to_date": [">=", today()]},
		pluck="name",
		limit_page_length=0,
	)


def _holidays(ctx):
	lists = _holiday_lists()
	if not lists:
		return {"rows": []}

	filters = {"parent": ["in", lists], "holiday_date": [">=", str(ctx.today)]}
	if not SHOW_WEEKLY_OFFS:
		filters["weekly_off"] = 0

	rows = frappe.get_list(
		"Holiday",
		parent_doctype="Holiday List",
		filters=filters,
		fields=["holiday_date", "description", "weekly_off", "custom_holiday_type"],
		order_by="holiday_date asc",
		limit_page_length=0,
	)

	seen, out = set(), []
	for r in rows:
		name = strip_html_tags(r.description or "").strip()
		key = (str(r.holiday_date), name)
		if key in seen:  # same holiday present in more than one list
			continue
		seen.add(key)
		out.append(
			{
				"date": str(r.holiday_date),
				"name": name,
				"type": r.custom_holiday_type or ("Weekly off" if r.weekly_off else "Public"),
			}
		)
		if len(out) == HOLIDAY_LIMIT:
			break
	return {"rows": out}


# ---------------------------------------------------------------- metrics

def _metrics(ctx):
	end = min(ctx.end, ctx.today)
	span = date_diff(end, ctx.start) + 1
	prev_end = add_days(ctx.start, -1)
	prev_start = add_days(prev_end, -(span - 1))

	att = _attendance_rate(ctx.all_ids, ctx.start, end)
	att_prev = _attendance_rate(ctx.all_ids, prev_start, prev_end)

	attr = _attrition(ctx, ctx.start, end)
	attr_prev = _attrition(ctx, prev_start, prev_end)

	pay = _payroll(ctx.all_ids, ctx.start, ctx.end)
	pay_prev = _payroll(ctx.all_ids, prev_start, prev_end)

	lwp = frappe.get_list("Leave Type", filters={"is_lwp": 1}, pluck="name", limit_page_length=0)
	bal = _leave_balance_on(ctx.active_ids, end, lwp)
	bal_prev = _leave_balance_on(ctx.active_ids, prev_end, lwp)

	return [
		{"key": "attendance", "value": att, "delta":  round(att - att_prev, 1)},
		{"key": "attrition", "value": attr, "delta": round(attr - attr_prev, 1)},
		{"key": "payroll", "value": pay, "delta": round((pay - pay_prev) / pay_prev * 100, 1) if pay_prev else 0},
		{"key": "leave_balance", "value": round(bal, 1), "delta": round(bal - bal_prev, 1)},
	]


def _attendance_rate(ids, start, end):
	if not ids or start > end:
		return 0.0
	statuses = frappe.get_list(
		"Attendance",
		filters={
			"employee": ["in", ids],
			"docstatus": 1,
			"attendance_date": ["between", [str(start), str(end)]],
			"status": ["in", ["Present", "Absent", "Half Day", "Work From Home"]],
		},
		pluck="status",
		limit_page_length=0,
	)
	if not statuses:
		return 0.0
	credit = sum(1 if s in ("Present", "Work From Home") else 0.5 if s == "Half Day" else 0 for s in statuses)
	return round(credit / len(statuses) * 100, 1)


def _headcount_on(ctx, day):
	n = 0
	for e in ctx.employees:
		if not e.date_of_joining or getdate(e.date_of_joining) > day:
			continue
		if e.status == "Left" and e.relieving_date and getdate(e.relieving_date) <= day:
			continue
		n += 1
	return n


def _attrition(ctx, start, end):
	if start > end:
		return 0.0
	left = sum(
		1
		for e in ctx.employees
		if e.status == "Left" and e.relieving_date and start <= getdate(e.relieving_date) <= end
	)
	avg = (_headcount_on(ctx, add_days(start, -1)) + _headcount_on(ctx, end)) / 2
	return round(left / avg * 100, 1) if avg else 0.0


def _payroll(ids, start, end):
	if not ids:
		return 0.0
	rows = frappe.get_list(
		"Salary Slip",
		filters={"employee": ["in", ids], "docstatus": 1, "start_date": ["between", [str(start), str(end)]]},
		pluck="base_gross_pay",
		limit_page_length=0,
	)
	return round(sum(flt(r) for r in rows), 2)


def _leave_balance_on(ids, on_date, lwp):
	"""Average leave balance per employee, using HRMS's own balance calculation."""
	if not ids:
		return 0.0
	from hrms.hr.doctype.leave_application.leave_application import get_leave_balance_on

	rows = frappe.get_list(
		"Leave Ledger Entry",
		filters={"employee": ["in", ids], "docstatus": 1, "leave_type": ["not in", lwp or [""]]},
		fields=["employee", "leave_type"],
		limit_page_length=0,
	)
	pairs = {(r.employee, r.leave_type) for r in rows}
	total = sum(flt(get_leave_balance_on(emp, lt, on_date)) for emp, lt in pairs)
	return total / len(ids)


# ---------------------------------------------------------------- routes

def _routes(ctx, absent):
	t = str(ctx.today)
	emp_filters = {}
	if ctx.branch:
		emp_filters["branch"] = ctx.branch
	if ctx.department:
		emp_filters["department"] = ctx.department

	since = str(add_days(ctx.today, -(ABSENT_LOOKBACK_DAYS - 1)))
	f = EMP_DOC
	doc_scope = _scope(ctx, ctx.current_ids)

	routes = {
		"total": ["List", "Employee", {**emp_filters, "status": ["!=", "Left"]}],
		"active": ["List", "Employee", {**emp_filters, "status": "Active"}],
		"on_leave": [
			"List",
			"Leave Application",
			{
				"status": "Approved",
				"docstatus": 1,
				"from_date": ["<=", t],
				"to_date": [">=", t],
				**_scope(ctx, ctx.active_ids),
			},
		],
		"absentees": [
			"List",
			"Attendance",
			{
				"status": "Absent",
				"docstatus": 1,
				"attendance_date": ["between", [since, t]],
				"employee": ["in", list(absent) or [""]],
			},
		],
		"holidays": ["List", "Holiday List"],
	}
	if _exists(f["doctype"]):
		routes["expiring"] = [
			"List",
			f["doctype"],
			{f["expiry"]: ["between", [t, str(add_days(ctx.today, EXPIRY_WINDOW_DAYS))]], **EMP_DOC_EXTRA, **_doc_scope(f, doc_scope)},
		]
		routes["expired"] = ["List", f["doctype"], {f["expiry"]: ["<", t], **EMP_DOC_EXTRA, **_doc_scope(f, doc_scope)}]
	return routes


def _doc_scope(f, scope):
	# _scope() keys on "employee"; the document doctype may name that field differently
	return {f["employee"]: scope["employee"]} if scope else {}