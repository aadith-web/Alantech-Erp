# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Department Manager Dashboard: Employee Self Service > My Team (page my-team).

Request: the Reports To users get a My Team menu in Employee Self Service with a Department
Manager Dashboard (ClickUp 14yr2e5942j, follow-up of the CRM dashboards).

Who: a "team manager" is a user whose Active Employee has at least one Active employee reporting to
them (Employee.reports_to). Everyone else gets no My Team item (extend_bootinfo below) and
get_team_dashboard refuses them with NotATeamManagerError.

Team: the Active employees reporting to the manager, directly or through their own managers
(scope "all", default) or directly only (scope "direct"), optionally one department.

The figures are computed here for the team only (frappe.get_all scoped to the team ids, which is
the authorisation), so a manager sees the team's numbers even for records Frappe does not list for
them (e.g. Session Log, Overtime Log). A card links to a list only when that list really shows the
manager the same records (_visible); the list is filtered to the team.

Sections (get_team_dashboard):
* kpis: team size; present today (attendance Present / Work From Home / Half Day, or a check-in
  today) vs the same day last week; on leave today (approved leave or On Leave attendance); absent
  without leave (UNEXPLAINED_DAYS); documents expiring (EXPIRY_DAYS).
* trend: present / on leave / absent for the last TREND_DAYS working days (manager's holiday list).
* leave_summary: approved leave days in the month by leave type (holidays not counted).
* approvals: the team's pending Leave Applications (Open; for the manager's step those whose leave
  approver is the manager), Attendance Requests (draft), Overtime Logs (draft) and Expense Claims
  (draft, approval Draft).
* on_leave: who is on leave today, until when, and the expected return date (next working day).
* unexplained: absent days in the last UNEXPLAINED_DAYS without an open or approved leave, last
  day present.
* upcoming_leave: approved and requested leave in the next UPCOMING_DAYS.
* exceptions: late arrivals and early departures (Attendance late_entry / early_exit) and missing
  check-outs (Session Log missing_checkout) in the month up to today.
* documents: the team's Documents (not Rejected) expiring within EXPIRY_DAYS.
* calendar: the month, employee by employee (approved / requested leave, holidays) with the days
  on which OVERLAP_MIN or more team members are away.
* holidays: upcoming holidays of the holiday lists the team uses (and the list that continues each
  one after its To Date, e.g. next year's), with the branches they apply to.
* milestones: new joiners (month), probation (not confirmed), confirmations due, contract
  renewals and appraisals due (MILESTONE_DAYS), birthdays (BIRTHDAY_DAYS), work anniversaries.
* quick_actions: approve requests, team attendance, apply for own leave, team calendar.

Hooks: extend_bootinfo (My Team item + frappe.boot.alantech_team for ess_own_records.js).
Tests: alantech_erp.tests.test_team_dashboard.
"""

import calendar as pycal

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, get_first_day, get_last_day, getdate, now_datetime, strip_html, today

SIDEBAR = "Employee Self Service"
PAGE = "my-team"

PRESENT = ("Present", "Work From Home", "Half Day")
TREND_DAYS = 5
UNEXPLAINED_DAYS = 7
UPCOMING_DAYS = 30
EXPIRY_DAYS = 30
MILESTONE_DAYS = 30
BIRTHDAY_DAYS = 7
OVERLAP_MIN = 2
ROW_LIMIT = 6
HOLIDAY_LIMIT = 6
SCOPES = ("all", "direct")
MAX_DEPTH = 15

EMPLOYEE_FIELDS = [
	"name", "employee_name", "department", "designation", "image", "branch", "company", "user_id",
	"reports_to", "holiday_list", "date_of_joining", "date_of_birth", "scheduled_confirmation_date",
	"final_confirmation_date", "contract_end_date",
]


class NotATeamManagerError(frappe.PermissionError):
	pass


# ---------------------------------------------------------------- who / team
def my_employee(user=None):
	user = user or frappe.session.user
	if user in ("Guest", "Administrator"):
		return None
	return frappe.db.get_value(
		"Employee", {"user_id": user, "status": "Active"}, ["name", "employee_name", "company", "department"], as_dict=True
	)


def team_ids(employee, all_levels=True):
	"""Active employees reporting to `employee` (directly, or at any depth). Cycles are ignored."""
	seen, level, out = {employee}, [employee], []
	for _depth in range(MAX_DEPTH if all_levels else 1):
		level = [
			e for e in frappe.get_all("Employee", filters={"reports_to": ["in", level], "status": "Active"}, pluck="name")
			if e not in seen
		]
		if not level:
			break
		seen.update(level)
		out.extend(level)
	return out


def is_team_manager(user=None):
	me = my_employee(user)
	return bool(me and frappe.db.exists("Employee", {"reports_to": me.name, "status": "Active"}))


# ---------------------------------------------------------------- boot
def extend_bootinfo(bootinfo):
	"""My Team only for team managers; frappe.boot.alantech_team lists the team (all levels) so the
	ESS own-records list filter (public/js/ess_own_records.js) lets a list filtered to the team
	through."""
	me = my_employee() if frappe.session.user not in ("Guest", "Administrator") else None
	team = team_ids(me.name) if me else []
	bootinfo.alantech_team = team
	if team:
		return
	entry = (bootinfo.get("module_sidebars") or {}).get(SIDEBAR)
	if entry and entry.get("items"):
		entry["items"] = [i for i in entry["items"] if i.get("link_to") != PAGE]


# ---------------------------------------------------------------- helpers
def _month(month):
	"""'YYYY-MM' (default: this month) -> (first day, last day)."""
	try:
		day = getdate(f"{month}-01") if month else getdate(today())
	except Exception:
		day = getdate(today())
	return get_first_day(day), get_last_day(day)


def _pct(part, whole):
	return round(part * 100 / whole) if whole else 0


def _days(start, end):
	start, end = getdate(start), getdate(end)
	return [add_days(start, i) for i in range(date_diff(end, start) + 1)]


def _holiday_list_of(emp, company_lists):
	return emp.holiday_list or company_lists.get(emp.company)


def _load_holidays(ctx, lo, hi):
	"""{holiday list: {date: (description, weekly_off)}} for the lists the team (and manager) use."""
	companies = {e.company for e in ctx.emps.values()} | {ctx.me.company}
	ctx.company_lists = {
		c: frappe.db.get_value("Company", c, "default_holiday_list") for c in companies if c
	}
	lists = {_holiday_list_of(e, ctx.company_lists) for e in ctx.emps.values()}
	ctx.my_list = frappe.db.get_value("Employee", ctx.me.name, "holiday_list") or ctx.company_lists.get(ctx.me.company)
	lists = {x for x in lists | {ctx.my_list} if x}
	ctx.holidays = {x: {} for x in lists}
	if not lists:
		return
	owners = {}  # list whose holidays are read -> the team lists it continues
	for base in lists:
		for x in [base, *_continuations(base, hi)]:
			owners.setdefault(x, set()).add(base)
	for h in frappe.get_all(
		"Holiday",
		filters={"parenttype": "Holiday List", "parent": ["in", list(owners)], "holiday_date": ["between", [lo, hi]]},
		fields=["parent", "holiday_date", "description", "weekly_off"],
	):
		for base in owners[h.parent]:
			ctx.holidays[base][getdate(h.holiday_date)] = (strip_html(h.description or "").strip(), cint(h.weekly_off))


def _continuations(holiday_list, until):
	"""The lists that carry `holiday_list` on after its To Date (next year's list starting the day
	after), up to `until`: employees keep last year's list until HR moves them."""
	out, current = [], holiday_list
	while len(out) < 3:
		to_date = frappe.db.get_value("Holiday List", current, "to_date")
		if not to_date or getdate(to_date) >= getdate(until):
			break
		nxt = frappe.db.get_value("Holiday List", {"from_date": add_days(to_date, 1)}, "name")
		if not nxt or nxt == holiday_list or nxt in out:
			break
		out.append(nxt)
		current = nxt
	return out


def _is_holiday(ctx, emp_id, day):
	hl = _holiday_list_of(ctx.emps[emp_id], ctx.company_lists)
	return bool(hl and getdate(day) in ctx.holidays.get(hl, {}))


def _my_holiday(ctx, day):
	return bool(ctx.my_list and getdate(day) in ctx.holidays.get(ctx.my_list, {}))


def _row(ctx, emp_id, **extra):
	e = ctx.emps.get(emp_id) or frappe._dict()
	return {"employee": emp_id, "name": e.employee_name or emp_id, "image": e.image, "designation": e.designation, **extra}


def _visible(ctx, doctype):
	"""True when the manager's own list of `doctype`, filtered to the team, shows every team record
	(role permissions and permission query conditions included): only then does a card link to it."""
	if doctype in ctx.visible:
		return ctx.visible[doctype]
	ok = False
	try:
		if frappe.has_permission(doctype, "read"):
			filters = {"employee": ["in", ctx.ids or ["__none__"]]}
			total = frappe.db.count(doctype, filters)
			ok = total == 0 or len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=0)) == total
	except frappe.PermissionError:
		ok = False
	ctx.visible[doctype] = ok
	return ok


def _route(ctx, doctype, filters=None, employees=None):
	if not _visible(ctx, doctype):
		return None
	f = dict(filters or {})
	f["employee"] = ["in", list(employees if employees is not None else ctx.ids)]
	return ["List", doctype, f]


# ---------------------------------------------------------------- data loads
def _attendance(ctx, lo, hi):
	rows = frappe.get_all(
		"Attendance",
		filters={"employee": ["in", ctx.ids], "docstatus": 1, "attendance_date": ["between", [lo, hi]]},
		fields=["name", "employee", "attendance_date", "status", "leave_type", "late_entry", "early_exit", "in_time", "out_time"],
	)
	ctx.att = {(r.employee, getdate(r.attendance_date)): r for r in rows}
	return rows


def _leaves(ctx, lo, hi):
	ctx.leaves = frappe.get_all(
		"Leave Application",
		filters={
			"employee": ["in", ctx.ids], "docstatus": ["<", 2], "status": ["in", ["Open", "Approved"]],
			"from_date": ["<=", hi], "to_date": [">=", lo],
		},
		fields=["name", "employee", "leave_type", "from_date", "to_date", "half_day", "half_day_date",
		        "total_leave_days", "status", "leave_approver", "docstatus"],
		order_by="from_date asc",
	)
	for lv in ctx.leaves:
		lv.from_date, lv.to_date = getdate(lv.from_date), getdate(lv.to_date)


def _approved_leave_on(ctx, emp_id, day):
	return next(
		(lv for lv in ctx.leaves if lv.employee == emp_id and lv.status == "Approved" and lv.docstatus == 1
		 and lv.from_date <= day <= lv.to_date),
		None,
	)


def _checked_in(ctx, day):
	start = f"{day} 00:00:00"
	end = f"{day} 23:59:59"
	return set(
		frappe.get_all(
			"Employee Checkin", filters={"employee": ["in", ctx.ids], "time": ["between", [start, end]]}, pluck="employee"
		)
	)


def _day_status(ctx, day, checked_in=frozenset()):
	"""{employee: 'present' | 'leave' | 'absent' | None} for one day."""
	out = {}
	for emp_id in ctx.ids:
		att = ctx.att.get((emp_id, day))
		if _approved_leave_on(ctx, emp_id, day) or (att and att.status == "On Leave"):
			out[emp_id] = "leave"
		elif (att and att.status in PRESENT) or emp_id in checked_in:
			out[emp_id] = "present"
		elif att and att.status == "Absent":
			out[emp_id] = "absent"
		else:
			out[emp_id] = None
	return out


# ---------------------------------------------------------------- sections
def _kpis(ctx, today_status, last_week_status, unexplained, documents):
	n = len(ctx.ids)
	present = sum(1 for s in today_status.values() if s == "present")
	before = sum(1 for s in last_week_status.values() if s == "present")
	leave = sum(1 for s in today_status.values() if s == "leave")
	return {
		"team": {"value": n, "direct": len(ctx.direct), "on_leave": leave,
		         "route": ["List", "Employee", {"name": ["in", ctx.ids]}] if n and frappe.has_permission("Employee", "read") else None},
		"present": {"value": present, "pct": _pct(present, n), "change": _pct(present, n) - _pct(before, n),
		            "route": _route(ctx, "Attendance", {"attendance_date": str(ctx.today), "status": ["in", list(PRESENT)]})},
		"on_leave": {"value": leave, "pct": _pct(leave, n), "route": _route(ctx, "Leave Application", {
			"status": "Approved", "from_date": ["<=", str(ctx.today)], "to_date": [">=", str(ctx.today)]})},
		"unexplained": {"value": len(unexplained["rows_all"]), "route": unexplained["route"]},
		"documents": {"value": documents["total"], "route": documents["route"]},
	}


def _trend(ctx):
	days, day = [], ctx.today
	while len(days) < TREND_DAYS and date_diff(ctx.today, day) < 31:
		if not _my_holiday(ctx, day) and (ctx.my_list or day.weekday() != 6):
			days.append(day)
		day = add_days(day, -1)
	out = []
	for d in reversed(days):
		status = _day_status(ctx, d, ctx.checked_in_today if d == ctx.today else frozenset())
		out.append({
			"date": str(d),
			"present": sum(1 for s in status.values() if s == "present"),
			"leave": sum(1 for s in status.values() if s == "leave"),
			"absent": sum(1 for s in status.values() if s == "absent"),
		})
	return out


def _leave_days_in(ctx, lv, start, end):
	days = 0.0
	for d in _days(max(lv.from_date, start), min(lv.to_date, end)):
		if _is_holiday(ctx, lv.employee, d):
			continue
		days += 0.5 if (lv.half_day and lv.half_day_date and getdate(lv.half_day_date) == d) else 1
	return days


def _leave_summary(ctx):
	by_type = {}
	for lv in ctx.leaves:
		if lv.status != "Approved" or lv.docstatus != 1:
			continue
		days = _leave_days_in(ctx, lv, ctx.start, ctx.end)
		if days:
			by_type[lv.leave_type] = by_type.get(lv.leave_type, 0) + days
	total = sum(by_type.values())
	rows = [{"leave_type": k, "days": flt(v, 1), "pct": _pct(v, total),
	         "route": _route(ctx, "Leave Application", {"leave_type": k, "status": "Approved",
	                                                     "from_date": ["<=", str(ctx.end)], "to_date": [">=", str(ctx.start)]})}
	        for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])]
	return {"total": flt(total, 1), "rows": rows}


def _approvals(ctx):
	user = frappe.session.user
	specs = [
		("leave", "Leave Requests", "Leave Application", {"docstatus": 0, "status": "Open"}),
		("attendance", "Attendance Regularization", "Attendance Request", {"docstatus": 0}),
		("overtime", "Overtime", "Overtime Log", {"docstatus": 0}),
		("expense", "Expense Claims", "Expense Claim", {"docstatus": 0, "approval_status": "Draft"}),
	]
	out = []
	for key, label, doctype, filters in specs:
		if not frappe.db.exists("DocType", doctype):
			continue
		names = frappe.get_all(doctype, filters={**filters, "employee": ["in", ctx.ids]}, pluck="name")
		row = {"key": key, "label": label, "doctype": doctype, "count": len(names), "route": _route(ctx, doctype, filters)}
		if key == "leave":
			row["mine"] = frappe.db.count(doctype, {**filters, "employee": ["in", ctx.ids], "leave_approver": user})
		out.append(row)
	return {"total": sum(r["count"] for r in out), "rows": out}


def _next_working_day(ctx, emp_id, day):
	for i in range(1, 15):
		d = add_days(day, i)
		if not _is_holiday(ctx, emp_id, d):
			return d
	return add_days(day, 1)


def _on_leave(ctx, today_status):
	rows = []
	for emp_id, s in today_status.items():
		if s != "leave":
			continue
		lv = _approved_leave_on(ctx, emp_id, ctx.today)
		att = ctx.att.get((emp_id, ctx.today))
		to_date = lv.to_date if lv else ctx.today
		rows.append(_row(
			ctx, emp_id,
			leave_type=(lv.leave_type if lv else att.leave_type) or "",
			from_date=str(lv.from_date if lv else ctx.today), to_date=str(to_date),
			days=flt(lv.total_leave_days, 1) if lv else 1,
			returns=str(_next_working_day(ctx, emp_id, to_date)),
			route=["Form", "Leave Application", lv.name] if lv and _visible(ctx, "Leave Application") else None,
		))
	rows.sort(key=lambda r: r["to_date"])
	return {"total": len(rows), "rows": rows[:ROW_LIMIT], "route": _route(ctx, "Leave Application", {
		"status": "Approved", "from_date": ["<=", str(ctx.today)], "to_date": [">=", str(ctx.today)]})}


def _unexplained(ctx):
	since = add_days(ctx.today, -(UNEXPLAINED_DAYS - 1))
	absent = {}
	for (emp_id, day), att in ctx.att.items():
		if att.status != "Absent" or not (since <= day <= ctx.today):
			continue
		covered = any(lv.employee == emp_id and lv.from_date <= day <= lv.to_date for lv in ctx.leaves)
		if not covered:
			absent.setdefault(emp_id, []).append(day)
	last_present = {}
	if absent:
		for emp_id, last in frappe.db.sql(
			"""select employee, max(attendance_date) from `tabAttendance`
			where employee in %(ids)s and docstatus = 1 and status in %(present)s group by employee""",
			{"ids": tuple(absent), "present": PRESENT},
		):
			last_present[emp_id] = str(last) if last else None
	rows = [
		_row(ctx, emp_id, days=len(days), dates=[str(d) for d in sorted(days)], last_present=last_present.get(emp_id),
		     route=_route(ctx, "Attendance", {"status": "Absent", "attendance_date": ["between", [str(since), str(ctx.today)]]}, [emp_id]))
		for emp_id, days in absent.items()
	]
	rows.sort(key=lambda r: (-r["days"], r["name"]))
	return {
		"rows_all": rows, "rows": rows[:ROW_LIMIT], "days": UNEXPLAINED_DAYS,
		"route": _route(ctx, "Attendance", {"status": "Absent", "attendance_date": ["between", [str(since), str(ctx.today)]]},
		                list(absent) or ctx.ids) if absent else None,
	}


def _upcoming_leave(ctx):
	end = add_days(ctx.today, UPCOMING_DAYS)
	rows = [
		_row(ctx, lv.employee, leave_type=lv.leave_type, from_date=str(lv.from_date), to_date=str(lv.to_date),
		     days=flt(lv.total_leave_days, 1), status="Approved" if lv.status == "Approved" else "Requested",
		     route=["Form", "Leave Application", lv.name] if _visible(ctx, "Leave Application") else None)
		for lv in ctx.leaves if lv.to_date >= ctx.today and lv.from_date <= end and lv.from_date > ctx.today
	]
	return {
		"total": len(rows), "approved": sum(1 for r in rows if r["status"] == "Approved"),
		"requested": sum(1 for r in rows if r["status"] == "Requested"), "rows": rows[:ROW_LIMIT], "days": UPCOMING_DAYS,
		"route": _route(ctx, "Leave Application", {"status": ["in", ["Open", "Approved"]], "docstatus": ["<", 2],
		                                           "from_date": ["between", [str(add_days(ctx.today, 1)), str(end)]]}),
	}


def _exceptions(ctx):
	end = min(ctx.end, ctx.today)
	rows, counts = [], {"late": 0, "early": 0, "missing": 0}
	for (emp_id, day), att in ctx.att.items():
		if not (ctx.start <= day <= end):
			continue
		if att.late_entry:
			counts["late"] += 1
			rows.append(_row(ctx, emp_id, kind="late", date=str(day), time=str(att.in_time)[11:16] if att.in_time else ""))
		if att.early_exit:
			counts["early"] += 1
			rows.append(_row(ctx, emp_id, kind="early", date=str(day), time=str(att.out_time)[11:16] if att.out_time else ""))
	if frappe.db.exists("DocType", "Session Log"):
		for s in frappe.get_all(
			"Session Log",
			filters={"employee": ["in", ctx.ids], "missing_checkout": 1, "log_date": ["between", [ctx.start, end]]},
			fields=["employee", "log_date"],
		):
			counts["missing"] += 1
			rows.append(_row(ctx, s.employee, kind="missing", date=str(s.log_date), time=""))
	rows.sort(key=lambda r: (r["date"], r["name"]), reverse=True)
	span = ["between", [str(ctx.start), str(end)]]
	return {
		"counts": counts, "rows": rows[:ROW_LIMIT],
		"routes": {
			"late": _route(ctx, "Attendance", {"late_entry": 1, "attendance_date": span}),
			"early": _route(ctx, "Attendance", {"early_exit": 1, "attendance_date": span}),
			"missing": _route(ctx, "Session Log", {"missing_checkout": 1, "log_date": span}),
		},
	}


def _documents(ctx):
	if not frappe.db.exists("DocType", "Document"):
		return {"total": 0, "rows": [], "route": None}
	window = ["between", [str(ctx.today), str(add_days(ctx.today, EXPIRY_DAYS))]]
	docs = frappe.get_all(
		"Document",
		filters={"employee": ["in", ctx.ids], "expiry_date": window, "approval_status": ["!=", "Rejected"]},
		fields=["name", "employee", "document_type", "expiry_date"],
		order_by="expiry_date asc",
	)
	visible = _visible(ctx, "Document")
	rows = [_row(ctx, d.employee, document=d.document_type, expiry=str(d.expiry_date),
	             days_left=date_diff(d.expiry_date, ctx.today), route=["Form", "Document", d.name] if visible else None)
	        for d in docs]
	return {"total": len(rows), "rows": rows[:ROW_LIMIT], "days": EXPIRY_DAYS,
	        "route": _route(ctx, "Document", {"expiry_date": window})}


def _calendar(ctx):
	days = _days(ctx.start, ctx.end)
	header = [{"date": str(d), "day": d.day, "dow": d.weekday(), "holiday": _my_holiday(ctx, d)} for d in days]
	rows, away = [], [0] * len(days)
	for emp_id in sorted(ctx.ids, key=lambda e: ctx.emps[e].employee_name or e):
		own = [lv for lv in ctx.leaves if lv.employee == emp_id and lv.to_date >= ctx.start and lv.from_date <= ctx.end]
		if not own:
			continue
		cells = []
		for i, d in enumerate(days):
			lv = next((x for x in own if x.from_date <= d <= x.to_date), None)
			if _is_holiday(ctx, emp_id, d):
				cells.append("H")
			elif lv:
				cells.append("A" if lv.status == "Approved" else "R")
				away[i] += 1
			else:
				cells.append("")
		rows.append(_row(ctx, emp_id, cells=cells))
	overlaps = [{"date": str(days[i]), "count": n} for i, n in enumerate(away) if n >= OVERLAP_MIN]
	return {"days": header, "rows": rows, "away": away, "overlaps": overlaps, "overlap_min": OVERLAP_MIN,
	        "route": _route(ctx, "Leave Application", {"status": ["in", ["Open", "Approved"]],
	                                                   "from_date": ["<=", str(ctx.end)], "to_date": [">=", str(ctx.start)]})}


def _holidays(ctx):
	lists = {}
	for e in ctx.emps.values():
		hl = _holiday_list_of(e, ctx.company_lists)
		if hl:
			lists.setdefault(hl, set()).add(e.branch or e.company or "")
	seen, rows = {}, []
	for hl, branches in lists.items():
		for day, (name, weekly_off) in ctx.holidays.get(hl, {}).items():
			if weekly_off or day < ctx.today:
				continue
			key = (day, name)
			if key not in seen:
				seen[key] = {"date": str(day), "name": name, "where": set()}
			seen[key]["where"].update(b for b in branches if b)
	for r in sorted(seen.values(), key=lambda r: r["date"])[:HOLIDAY_LIMIT]:
		rows.append({**r, "where": sorted(r["where"]), "days_left": date_diff(r["date"], ctx.today)})
	return {"rows": rows}


def _next_anniversary(day, today_, years_min=0):
	"""Next yearly occurrence of `day` from today_ (29 Feb -> 28 Feb in common years)."""
	if not day:
		return None
	day = getdate(day)
	for year in (today_.year, today_.year + 1):
		d = min(day.day, pycal.monthrange(year, day.month)[1])
		nxt = getdate(f"{year}-{day.month:02d}-{d:02d}")
		if nxt >= today_ and year - day.year >= years_min:
			return nxt
	return None


def _milestones(ctx):
	t, horizon = ctx.today, add_days(ctx.today, MILESTONE_DAYS)
	rows, tiles = [], {"new_joiners": 0, "probation": 0, "confirmations": 0, "contracts": 0, "appraisals": 0,
	                   "birthdays": 0, "anniversaries": 0}
	for e in ctx.emps.values():
		if e.date_of_joining and ctx.start <= getdate(e.date_of_joining) <= ctx.end:
			tiles["new_joiners"] += 1
			rows.append(_row(ctx, e.name, kind="joined", date=str(e.date_of_joining)))
		if not e.final_confirmation_date and e.scheduled_confirmation_date:
			due = getdate(e.scheduled_confirmation_date)
			if due >= add_days(t, -90):
				tiles["probation"] += 1
			if due <= horizon and due >= add_days(t, -90):
				tiles["confirmations"] += 1
				rows.append(_row(ctx, e.name, kind="probation", date=str(due), overdue=due < t))
		if e.contract_end_date and t <= getdate(e.contract_end_date) <= horizon:
			tiles["contracts"] += 1
			rows.append(_row(ctx, e.name, kind="contract", date=str(e.contract_end_date)))
		bday = _next_anniversary(e.date_of_birth, t)
		if bday and date_diff(bday, t) <= BIRTHDAY_DAYS:
			tiles["birthdays"] += 1
			rows.append(_row(ctx, e.name, kind="birthday", date=str(bday)))
		anniv = _next_anniversary(e.date_of_joining, t, years_min=1)
		if anniv and anniv <= horizon:
			tiles["anniversaries"] += 1
			rows.append(_row(ctx, e.name, kind="anniversary", date=str(anniv),
			                 years=anniv.year - getdate(e.date_of_joining).year))
	if frappe.db.exists("DocType", "Appraisal"):
		for a in frappe.get_all(
			"Appraisal",
			filters={"employee": ["in", ctx.ids], "docstatus": 0, "end_date": ["between", [t, horizon]]},
			fields=["name", "employee", "end_date", "appraisal_cycle"],
		):
			tiles["appraisals"] += 1
			rows.append(_row(ctx, a.employee, kind="appraisal", date=str(a.end_date), detail=a.appraisal_cycle,
			                 route=["Form", "Appraisal", a.name] if _visible(ctx, "Appraisal") else None))
	rows.sort(key=lambda r: r["date"])
	upcoming = [r for r in rows if r["kind"] != "joined"]
	return {"tiles": tiles, "rows": upcoming[:8], "days": MILESTONE_DAYS, "birthday_days": BIRTHDAY_DAYS}


def _quick_actions(ctx, approvals):
	leave = next((r for r in approvals["rows"] if r["key"] == "leave"), None)
	first_pending = next((r for r in approvals["rows"] if r["count"] and r["route"]), None)
	return [
		{"key": "approve", "label": "Approve Requests", "route": (first_pending or leave or {}).get("route")},
		{"key": "attendance", "label": "Team Attendance",
		 "route": _route(ctx, "Attendance", {"attendance_date": ["between", [str(ctx.start), str(ctx.end)]]})},
		{"key": "apply", "label": "Apply for Leave", "new": "Leave Application", "values": {"employee": ctx.me.name}},
		{"key": "calendar", "label": "Team Calendar", "anchor": "calendar"},
	]


def _options(me, all_ids):
	emps = frappe.get_all("Employee", filters={"name": ["in", all_ids]}, fields=["department"]) if all_ids else []
	counts = {}
	for e in emps:
		counts[e.department or ""] = counts.get(e.department or "", 0) + 1
	names = dict(frappe.get_all("Department", filters={"name": ["in", [d for d in counts if d]]},
	                            fields=["name", "department_name"], as_list=True)) if counts else {}
	departments = [{"value": d, "label": names.get(d) or d, "count": n} for d, n in sorted(counts.items()) if d]
	if counts.get(""):
		departments.append({"value": "__none__", "label": _("No Department"), "count": counts[""]})
	return {"departments": departments, "scopes": [{"value": "all", "label": _("Whole Team")},
	                                               {"value": "direct", "label": _("Direct Reports")}]}


# ---------------------------------------------------------------- API
@frappe.whitelist()
def get_team_dashboard(department=None, scope="all", month=None):
	me = my_employee()
	all_ids = team_ids(me.name) if me else []
	if not all_ids:
		frappe.throw(
			_("My Team is for employees who have team members reporting to them."),
			NotATeamManagerError, title=_("No team"),
		)
	scope = scope if scope in SCOPES else "all"
	direct = team_ids(me.name, all_levels=False)
	ids = all_ids if scope == "all" else direct
	start, end = _month(month)

	emps = frappe.get_all("Employee", filters={"name": ["in", ids]}, fields=EMPLOYEE_FIELDS)
	if department:
		emps = [e for e in emps if (e.department or "__none__") == department]
	ctx = frappe._dict(
		me=me, today=getdate(today()), start=start, end=end, emps={e.name: e for e in emps},
		ids=[e.name for e in emps], direct=[e for e in direct if e in {x.name for x in emps}], visible={},
		leaves=[], att={},
	)
	base = {
		"manager": {"employee": me.name, "name": me.employee_name},
		"filters": {"department": department or "", "scope": scope, "month": str(start)[:7]},
		"month": {"start": str(start), "end": str(end)},
		"options": _options(me, all_ids),
		"today": str(ctx.today),
		"generated": str(now_datetime())[:16],
	}
	if not ctx.ids:
		return {**base, "empty": True}

	lo = min(start, add_days(ctx.today, -31))
	hi = max(end, add_days(ctx.today, max(UPCOMING_DAYS, MILESTONE_DAYS, EXPIRY_DAYS) + 15))
	_load_holidays(ctx, lo, hi)
	_attendance(ctx, lo, max(end, ctx.today))
	_leaves(ctx, lo, hi)
	ctx.checked_in_today = _checked_in(ctx, ctx.today)

	today_status = _day_status(ctx, ctx.today, ctx.checked_in_today)
	last_week = add_days(ctx.today, -7)
	last_week_status = _day_status(ctx, last_week, _checked_in(ctx, last_week))
	unexplained = _unexplained(ctx)
	documents = _documents(ctx)
	approvals = _approvals(ctx)
	return {
		**base,
		"empty": False,
		"kpis": _kpis(ctx, today_status, last_week_status, unexplained, documents),
		"trend": _trend(ctx),
		"leave_summary": _leave_summary(ctx),
		"approvals": approvals,
		"on_leave": _on_leave(ctx, today_status),
		"unexplained": {k: v for k, v in unexplained.items() if k != "rows_all"},
		"upcoming_leave": _upcoming_leave(ctx),
		"exceptions": _exceptions(ctx),
		"documents": documents,
		"calendar": _calendar(ctx),
		"holidays": _holidays(ctx),
		"milestones": _milestones(ctx),
		"quick_actions": _quick_actions(ctx, approvals),
	}
