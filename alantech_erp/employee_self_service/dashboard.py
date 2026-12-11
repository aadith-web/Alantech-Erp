# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Self Service dashboard (page ess-dashboard, the portal's Home).

Everything is about the signed-in user's own active Employee (user_id = session user); a user
without one gets {"employee": None}.

get_dashboard()            the whole page: header, KPI cards, leave balance, documents expiring,
                           pending leave applications, announcements, upcoming holidays, and the
                           current month (get_month_view)
get_month_view(month)      "YYYY-MM": attendance summary + calendar (holidays, weekly offs, leaves,
                           training events) for the month picker / calendar arrows

Rules
* Attendance (This Month): present days (Present, Work From Home, Half Day as 0.5) out of the
  working days from the 1st to today (days on the employee's holiday list are not working days).
* Leave Balance: HRMS's get_leave_details on today (allocations of the current period), without
  Leave Without Pay types.
* Documents Expiring: the employee's Documents with an expiry date from today to today + 10 days.
* Pending Leave Requests: Leave Applications still Open (draft, awaiting approval).
* Announcements: the latest Notes the user may read (public ones, or their own); "New" for 7 days.
"""

import frappe
from frappe.utils import add_days, add_months, date_diff, flt, get_first_day, get_last_day, getdate, strip_html, today

EXPIRY_DAYS = 10
NEW_DAYS = 7
PRESENT = ("Present", "Work From Home")


def _me():
	if frappe.session.user in ("Guest", "Administrator"):
		return None
	return frappe.db.get_value(
		"Employee",
		{"user_id": frappe.session.user, "status": "Active"},
		["name", "employee_name", "designation", "department", "image", "company"],
		as_dict=True,
	)


def _holiday_list(employee):
	from erpnext.setup.doctype.employee.employee import get_holiday_list_for_employee

	return get_holiday_list_for_employee(employee, raise_exception=False)


def _holidays(employee, start, end):
	holiday_list = _holiday_list(employee)
	if not holiday_list:
		return []
	return frappe.get_all(
		"Holiday",
		filters={"parent": holiday_list, "parenttype": "Holiday List", "holiday_date": ["between", [start, end]]},
		fields=["holiday_date", "description", "weekly_off"],
		order_by="holiday_date asc",
	)


def _attendance_counts(employee, start, end):
	counts = {"Present": 0, "Absent": 0, "On Leave": 0, "Half Day": 0, "Work From Home": 0}
	for status in frappe.get_all(
		"Attendance",
		filters={"employee": employee, "docstatus": 1, "attendance_date": ["between", [start, end]]},
		pluck="status",
	):
		counts[status] = counts.get(status, 0) + 1
	return counts


def _abbr(leave_type):
	words = [w for w in leave_type.replace("-", " ").split() if w[:1].isalnum()]
	return "".join(w[0] for w in words).upper()[:3] or leave_type[:2].upper()


def attendance_this_month(employee, on=None):
	on = getdate(on or today())
	start = get_first_day(on)
	counts = _attendance_counts(employee, start, on)
	holidays = len(_holidays(employee, start, on))
	working = max(date_diff(on, start) + 1 - holidays, 0)
	present = sum(counts[s] for s in PRESENT) + 0.5 * counts["Half Day"]
	return {
		"present": flt(present, 1),
		"working": working,
		"pct": round(present * 100 / working) if working else 0,
		"absent": counts["Absent"],
	}


def leave_balance(employee):
	from hrms.hr.doctype.leave_application.leave_application import get_leave_details

	details = get_leave_details(employee, today())
	lwp = set(details.get("lwps") or [])
	out = []
	for leave_type, row in (details.get("leave_allocation") or {}).items():
		if leave_type in lwp:
			continue
		out.append(
			{
				"leave_type": leave_type,
				"abbr": _abbr(leave_type),
				"balance": flt(row.get("remaining_leaves"), 1),
				"total": flt(row.get("total_leaves"), 1),
			}
		)
	return sorted(out, key=lambda r: r["leave_type"])


def documents_expiring(employee):
	start = getdate(today())
	rows = frappe.get_all(
		"Document",
		filters={"employee": employee, "expiry_date": ["between", [start, add_days(start, EXPIRY_DAYS)]]},
		fields=["name", "document_type", "expiry_date"],
		order_by="expiry_date asc",
	)
	for r in rows:
		r.days_left = date_diff(r.expiry_date, start)
	return rows


def pending_leaves(employee):
	return frappe.get_all(
		"Leave Application",
		filters={"employee": employee, "status": "Open", "docstatus": 0},
		fields=["name", "leave_type", "from_date", "to_date", "total_leave_days", "status"],
		order_by="from_date asc",
	)


def announcements(limit=5):
	cutoff = getdate(add_days(today(), -NEW_DAYS))
	rows = frappe.get_list(
		"Note",
		fields=["name", "title", "content", "creation"],
		order_by="creation desc",
		limit_page_length=limit,
	)
	return [
		{
			"name": r.name,
			"title": r.title,
			"excerpt": strip_html(r.content or "").strip()[:180],
			"date": getdate(r.creation),
			"is_new": getdate(r.creation) >= cutoff,
		}
		for r in rows
	]


def upcoming_holidays(employee, limit=5):
	start = getdate(today())
	rows = [h for h in _holidays(employee, start, add_months(start, 12)) if not h.weekly_off]
	return [{"date": h.holiday_date, "description": strip_html(h.description or "")} for h in rows[:limit]]


def _leave_events(employee, start, end):
	return frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"docstatus": ["<", 2],
			"status": ["in", ["Open", "Approved"]],
			"from_date": ["<=", end],
			"to_date": [">=", start],
		},
		fields=["name", "leave_type", "from_date", "to_date", "status"],
	)


def _training_events(employee, start, end):
	TE = frappe.qb.DocType("Training Event")
	TEE = frappe.qb.DocType("Training Event Employee")
	return (
		frappe.qb.from_(TE)
		.join(TEE)
		.on((TEE.parent == TE.name) & (TEE.parenttype == "Training Event"))
		.select(TE.name, TE.event_name, TE.start_time, TE.location)
		.where(
			(TEE.employee == employee)
			& (TE.docstatus < 2)
			& (TE.start_time >= start)
			& (TE.start_time < add_days(end, 1))
		)
		.orderby(TE.start_time)
	).run(as_dict=True)


def _parse_month(month):
	try:
		return get_first_day(getdate(f"{month}-01")) if month else get_first_day(today())
	except Exception:
		frappe.throw(frappe._("Month must be YYYY-MM"))


@frappe.whitelist()
def get_month_view(month=None):
	emp = _me()
	if not emp:
		return {"employee": None}
	start = _parse_month(month)
	end = get_last_day(start)
	counts = _attendance_counts(emp.name, start, end)
	present = counts["Present"] + counts["Work From Home"]
	summary = {
		"present": present,
		"absent": counts["Absent"],
		"on_leave": counts["On Leave"],
		"half_day": counts["Half Day"],
		"total": present + counts["Absent"] + counts["On Leave"] + counts["Half Day"],
	}

	days = {}  # "YYYY-MM-DD": [kinds]
	events = []

	def mark(day, kind):
		days.setdefault(str(day), [])
		if kind not in days[str(day)]:
			days[str(day)].append(kind)

	for h in _holidays(emp.name, start, end):
		kind = "weekly_off" if h.weekly_off else "holiday"
		mark(h.holiday_date, kind)
		if kind == "holiday":
			events.append({"date": h.holiday_date, "kind": kind, "title": strip_html(h.description or "") or frappe._("Holiday")})
	for leave in _leave_events(emp.name, start, end):
		day = max(getdate(leave.from_date), start)
		while day <= min(getdate(leave.to_date), end):
			mark(day, "leave")
			day = add_days(day, 1)
		events.append(
			{
				"date": max(getdate(leave.from_date), start),
				"to_date": leave.to_date,
				"kind": "leave",
				"title": leave.leave_type + (f" ({frappe._(leave.status)})" if leave.status != "Approved" else ""),
			}
		)
	for t in _training_events(emp.name, start, end):
		mark(getdate(t.start_time), "training")
		events.append({"date": getdate(t.start_time), "kind": "training", "title": t.event_name + (f" ({t.location})" if t.location else "")})

	now = getdate(today())
	if start <= now <= end:
		status = frappe.db.get_value("Attendance", {"employee": emp.name, "attendance_date": now, "docstatus": 1}, "status")
		kinds = days.get(str(now), [])
		title = (
			frappe._(status)
			if status
			else frappe._("Holiday") if ("holiday" in kinds or "weekly_off" in kinds) else frappe._("Office / Work")
		)
		events.append({"date": now, "kind": "today", "title": title})

	events.sort(key=lambda e: (getdate(e["date"]), e["kind"] != "today"))
	return {"employee": emp.name, "month": str(start)[:7], "summary": summary, "days": days, "events": events}


@frappe.whitelist()
def get_dashboard():
	emp = _me()
	if not emp:
		return {"employee": None}
	balance = leave_balance(emp.name)
	docs = documents_expiring(emp.name)
	pending = pending_leaves(emp.name)
	return {
		"employee": emp,
		"attendance": attendance_this_month(emp.name),
		"leave_balance": balance,
		"leave_total": flt(sum(r["balance"] for r in balance), 1),
		"documents_expiring": docs,
		"pending_leaves": pending,
		"announcements": announcements(),
		"holidays": upcoming_holidays(emp.name),
		"month_view": get_month_view(),
	}
