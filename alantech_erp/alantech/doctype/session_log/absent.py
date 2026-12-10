# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Absent for a working day without any check-in.

Attendance is otherwise made only from check-ins (builder.py), so a day the employee never punched
had no attendance at all. Every day, for the last two days (a night / 24 hour shift's day is only
over the next morning), each employee who

* is Active, had joined by that day and was not yet relieved,
* has a shift that day (Shift Assignment or default shift) whose check-in window has ended,
* has no check-in inside that window,
* has no Session Log and no Attendance for the day (leave, attendance request, HR, ...),
* and the day is a working day on their holiday list (not a holiday / weekly off),

gets a Session Log built the normal way (builder.build_log): with no punches it calculates Absent,
or On Leave / Half Day for approved leave, and processing makes the Attendance (submitted when
Session Log Settings > Auto Submit Attendance). HR reviews / reopens it like any other log.

Session Log Settings > Mark Absent Without Check-in switches it off. Employees without a shift are
not tracked by check-ins and are skipped.

hooks.py: scheduler_events "daily" -> mark_absent_without_checkin
Backfill (HR / bench): mark_absent_for_range(from_date, to_date)
"""

import frappe
from frappe.utils import add_days, getdate, now_datetime, today

from alantech_erp.alantech.doctype.session_log.builder import build_log_safely
from alantech_erp.alantech.doctype.session_log.calculation import get_day_type, get_shift, get_shift_window
from alantech_erp.alantech.doctype.session_log_settings.session_log_settings import get_session_log_settings

DAYS_BACK = 2


def employees_on(day):
	return frappe.get_all(
		"Employee",
		filters={"status": "Active", "date_of_joining": ["<=", day]},
		or_filters=[["relieving_date", "is", "not set"], ["relieving_date", ">=", day]],
		pluck="name",
	)


def needs_absent(employee, day, now=None):
	"""True when `employee` should get an Absent (via a Session Log) for `day`."""
	day = getdate(day)
	shift = get_shift(frappe._dict(employee=employee, log_date=day, shift=None))
	if not shift:
		return False
	window = get_shift_window(day, shift)
	if (now or now_datetime()) <= window.actual_end:
		return False  # the shift's check-in window is still open
	if frappe.db.exists("Session Log", {"employee": employee, "log_date": day}):
		return False
	if frappe.db.exists("Attendance", {"employee": employee, "attendance_date": day, "docstatus": ["!=", 2]}):
		return False
	if frappe.db.exists(
		"Employee Checkin", {"employee": employee, "time": ["between", [window.actual_start, window.actual_end]]}
	):
		return False
	return get_day_type(employee, day, shift) == "Working Day"


def mark_absent_for_day(day, now=None, employees=None):
	"""Session Logs (-> Absent / On Leave attendance) for `day`. Returns the employees marked."""
	day = getdate(day)
	marked = []
	for employee in employees if employees is not None else employees_on(day):
		if not needs_absent(employee, day, now):
			continue
		if build_log_safely(employee, day):
			marked.append(employee)
		if not frappe.flags.in_test:
			frappe.db.commit()
	return marked


def mark_absent_without_checkin():
	"""Daily job."""
	if not get_session_log_settings().mark_absent_without_checkin:
		return
	for back in range(DAYS_BACK, 0, -1):
		mark_absent_for_day(add_days(today(), -back))


def mark_absent_for_range(from_date, to_date):
	"""Backfill, e.g. bench execute ...absent.mark_absent_for_range --kwargs '{"from_date": "2026-12-01", "to_date": "2026-12-09"}'"""
	day, end = getdate(from_date), min(getdate(to_date), getdate(add_days(today(), -1)))
	out = {}
	while day <= end:
		out[str(day)] = mark_absent_for_day(day)
		day = add_days(day, 1)
	return out
