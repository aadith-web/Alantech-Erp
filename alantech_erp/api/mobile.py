# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Attendance & Leave mobile app. Reference for the app developer: docs/mobile_api.md.

    Login      login, logout: an access token (api/mobile_auth.py). Frappe's own /api/method/login works too
    Home       get_home, check_in, check_out
    History    get_attendance_history
    Leave      get_leave, get_leave_days, apply_leave
    Approvals  get_approvals, approve_leave, reject_leave
    Profile    get_profile
    Bell       get_notifications, mark_notifications_read

Every answer is sent as {data, message, status_code, success}: api/mobile_response.py.

Every method works for the signed-in user's own Active Employee; the employee is never taken
from the request. The rules are those of the desk: IN / OUT order and missed check-outs
(setup/checkin_validation.py), shift location (HRMS), leave balance, and the Leave Approval workflow.

Face recognition runs on the phone. The server only stores what the app reports (Face Verified by App) and
the photo it sends, for HR to look at; it does not compare faces.
"""

import base64
import binascii
import io

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow, get_transitions, get_workflow_name
from frappe.utils import (
	add_months,
	cint,
	cstr,
	flt,
	get_datetime,
	get_first_day,
	get_last_day,
	get_system_timezone,
	getdate,
	now_datetime,
	strip_html,
	time_diff_in_hours,
)

from alantech_erp.api import mobile_auth
from alantech_erp.api.checkin_reminder import _last_log, _next_log

CHECKIN = "Employee Checkin"
LEAVE = "Leave Application"
HR_ROLE = "HR Manager"
MAX_PHOTO_BYTES = 3 * 1024 * 1024
PHOTO_TYPES = {"JPEG": "jpg", "PNG": "png"}
RECENT_DAYS = 3
MAX_ROWS = 100
STATUSES = ("Pending", "Approved", "Rejected")


# ------------------------------------------------------------------------------------- the employee
def _employee_of(user):
	if not user or user == "Guest":
		return None
	return frappe.db.get_value(
		"Employee",
		{"user_id": user, "status": "Active"},
		["name", "employee_name", "employee_number", "designation", "department", "branch", "image", "gender", "status"],
		as_dict=True,
	)


def _me():
	employee = _employee_of(frappe.session.user)
	if not employee:
		frappe.throw(_("No active employee is linked to this account. Please contact HR."), frappe.PermissionError)
	return employee


def _card(employee):
	return {
		"employee": employee.name,
		"employee_name": employee.employee_name,
		"employee_number": employee.employee_number,
		"designation": employee.designation,
		"department": employee.department,
		"branch": employee.branch,
		"image": employee.image,
		"status": employee.status,
	}


def _is_approver(employee, user=None):
	"""Show the Approvals tab: HR Manager, or the Leave Approver / Reports To of someone."""
	user = user or frappe.session.user
	return bool(
		HR_ROLE in frappe.get_roles(user)
		or frappe.db.exists("Employee", {"leave_approver": user, "status": "Active"})
		or frappe.db.exists("Employee", {"reports_to": employee.name, "status": "Active"})
	)


# -------------------------------------------------------------------------------------------- login
@frappe.whitelist(allow_guest=True, methods=["POST"])
def login(usr: str | None = None, pwd: str | None = None, otp: str | None = None, tmp_id: str | None = None) -> dict:
	"""Email and password -> access token, user type, Employee ID and name. The arguments are read by Frappe's
	own login checks (mobile_auth.authenticate). With two-factor login on, the first answer has
	otp_required and tmp_id; send otp and tmp_id to finish."""
	user, two_factor = mobile_auth.authenticate()
	if two_factor:
		return two_factor
	employee = _employee_of(user)
	if not employee:
		frappe.throw(_("No active employee is linked to this account. Please contact HR."), frappe.PermissionError)
	token, expires = mobile_auth.issue_token(user)
	return {
		"access_token": token,
		"token_type": "bearer",
		"expires_in": mobile_auth.TOKEN_DAYS * 24 * 60 * 60,
		"expires_at": _iso(expires),
		"Email": frappe.db.get_value("User", user, "email"),
		"UserType": _user_type(employee, user),
		"IsActive": True,  # nobody else gets a token
		"EmployeeId": employee.name,
		"EmployeeNumber": employee.employee_number,
		"FullName": employee.employee_name,
	}


def _user_type(employee, user):
	return "APPROVER" if _is_approver(employee, user) else "USER"


def _user_details(user, employee):
	more = frappe.db.get_value(
		"Employee",
		employee.name,
		["company", "cell_number", "date_of_joining", "employment_type", "reports_to", "default_shift"],
		as_dict=True,
	)
	return {
		"user_id": user,
		"email": frappe.db.get_value("User", user, "email"),
		"full_name": employee.employee_name,
		"user_type": _user_type(employee, user),
		"is_active": employee.status == "Active",
		"employee_id": employee.name,
		"employee_number": employee.employee_number,
		"designation": employee.designation,
		"department": employee.department,
		"branch": employee.branch,
		"company": more.company,
		"employment_type": more.employment_type,
		"date_of_joining": str(more.date_of_joining) if more.date_of_joining else None,
		"shift": more.default_shift,
		"reports_to": more.reports_to,
		"reports_to_name": frappe.db.get_value("Employee", more.reports_to, "employee_name") if more.reports_to else None,
		"mobile_no": more.cell_number,
		"image": employee.image,
	}


@frappe.whitelist(methods=["POST"])
def logout() -> dict:
	"""Ends the access token this request was sent with; other phones stay signed in."""
	mobile_auth.revoke_current_token()
	return {"logged_out": True}


# --------------------------------------------------------------------------------------------- home
@frappe.whitelist(methods=["GET"])
def get_home() -> dict:
	me = _me()
	today = getdate()
	recent = _attendance_days(me.name, add_months(today, -1), today)
	return {
		"user": _user_details(frappe.session.user, me),
		"employee": _card(me),
		"is_approver": _is_approver(me),
		"today": _today(me.name),
		"recent": [d for d in recent if d["date"] != str(today)][:RECENT_DAYS],
		"unread_notifications": _unread(),
	}


def _today(employee):
	"""The day being worked: today, or the day of a check-in still open from before midnight."""
	now = now_datetime()
	last = _last_log(employee)
	next_log, missing = _next_log(employee)
	is_open = bool(last and last.log_type == "IN" and not missing)
	since = get_datetime(last.time) if is_open else None
	day = getdate(since) if since else getdate(now)

	logs = _logs(employee, day, max(day, getdate(now)))
	sessions = _pair(logs, day)
	hours = _hours(sessions)
	if is_open:
		hours += max(time_diff_in_hours(now, since), 0)
	outs = [s["out"] for s in sessions if s["out"]]

	if missing:
		status = "Check-out Missing"
	elif is_open:
		status = "Checked In"
	else:
		status = "Checked Out" if sessions else "Not Checked In"
	return {
		"date": str(day),
		"status": status,
		"check_in": _iso(sessions[0]["in"]) if sessions else None,
		# empty while checked in: the day is not over
		"check_out": _iso(outs[-1]) if outs and not is_open else None,
		"total_hours": flt(hours, 2),
		"total_hours_text": _hours_text(hours),
		"can_check_in": next_log == "IN",
		"can_check_out": is_open,
		"missing_checkout_date": str(missing) if missing else None,
		"location_required": bool(frappe.db.get_single_value("HR Settings", "allow_geolocation_tracking")),
		"server_time": _iso(now),
		"time_zone": get_system_timezone(),
	}


@frappe.whitelist(methods=["POST"])
def check_in(face_verified: int | str | bool = 0, latitude=None, longitude=None, photo: str | None = None) -> dict:
	return _punch("IN", face_verified, latitude, longitude, photo)


@frappe.whitelist(methods=["POST"])
def check_out(face_verified: int | str | bool = 0, latitude=None, longitude=None, photo: str | None = None) -> dict:
	return _punch("OUT", face_verified, latitude, longitude, photo)


def _punch(log_type, face_verified, latitude, longitude, photo):
	me = _me()
	if frappe.utils.sbool(face_verified) not in (True, 1):
		frappe.throw(_("Face not verified. Please try again."), title=_("Face Not Verified"))
	image = _read_photo(photo) if photo else None

	# a double tap: the second request waits here, then the IN / OUT order refuses it
	frappe.db.get_value("Employee", me.name, "name", for_update=True)
	doc = frappe.new_doc(CHECKIN)
	doc.update(
		{
			"employee": me.name,
			"log_type": log_type,
			"time": now_datetime(),  # the server's clock, never the phone's
			"latitude": _coordinate(latitude, 90),
			"longitude": _coordinate(longitude, 180),
			"alt_from_mobile_app": 1,
			"alt_face_verified": 1,
		}
	)
	doc.insert()
	if image:
		_attach_photo(doc, *image)
	return {"name": doc.name, "log_type": log_type, "time": _iso(doc.time), "today": _today(me.name)}


def _coordinate(value, limit):
	if value in (None, ""):
		return None
	try:
		number = float(value)
	except (TypeError, ValueError):
		number = None
	if number is None or not -limit <= number <= limit:
		frappe.throw(_("The location sent is not valid."))
	return number


def _read_photo(photo):
	"""(bytes, extension) of a base64 JPEG / PNG, with or without the data:image/...;base64, start."""
	from PIL import Image

	text = cstr(photo)
	text = text.split(",", 1)[1] if text.startswith("data:") and "," in text else text
	if len(text) > MAX_PHOTO_BYTES * 4 / 3 + 4:
		frappe.throw(_("The photo is larger than {0} MB.").format(MAX_PHOTO_BYTES // (1024 * 1024)))
	try:
		content = base64.b64decode(text, validate=True)
		image = Image.open(io.BytesIO(content))
		image.verify()
		extension = PHOTO_TYPES[image.format]
	except (binascii.Error, ValueError, KeyError, OSError, SyntaxError, Image.DecompressionBombError):
		frappe.throw(_("The photo must be a JPEG or PNG image."))
	return content, extension


def _attach_photo(doc, content, extension):
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}.{extension}",
			"attached_to_doctype": CHECKIN,
			"attached_to_name": doc.name,
			"attached_to_field": "alt_checkin_photo",
			"is_private": 1,
			"content": content,
		}
	).insert(ignore_permissions=True)
	doc.db_set("alt_checkin_photo", file.file_url, update_modified=False)


# ------------------------------------------------------------------------------------------ history
@frappe.whitelist(methods=["GET"])
def get_attendance_history(month: str | None = None) -> dict:
	"""month: YYYY-MM, this month by default."""
	me = _me()
	first = _month_start(month)
	last = min(getdate(get_last_day(first)), max(getdate(), first))
	days = _attendance_days(me.name, first, last)
	worked = [d["total_hours"] for d in days if d["total_hours"]]
	average = sum(worked) / len(worked) if worked else 0
	present = sum({"Present": 1, "Work From Home": 1, "Half Day": 0.5}.get(d["status"], 0) for d in days)
	return {
		"month": first.strftime("%Y-%m"),
		"month_label": first.strftime("%B %Y"),
		"previous_month": add_months(first, -1).strftime("%Y-%m"),
		"present_days": present,
		"average_hours": flt(average, 2),
		"average_hours_text": _hours_text(average),
		"days": days,
	}


def _month_start(month):
	if not month:
		return getdate(get_first_day(getdate()))
	try:
		return frappe.utils.datetime.datetime.strptime(cstr(month), "%Y-%m").date()
	except ValueError:
		frappe.throw(_("Month must be written as YYYY-MM."))


def _attendance_days(employee, start, end):
	"""One row per day with punches or Attendance, latest first.

	Times and hours: the Session Log when there is one (it knows night shifts), else the punches.
	Status: the submitted Attendance; "Pending" until it is made."""
	start, end = getdate(start), getdate(end)
	days = {}

	logs = _logs(employee, start, end)
	for day in {getdate(l.time) for l in logs if l.log_type == "IN"}:
		if day > end:
			continue
		sessions = _pair(logs, day)
		outs = [s["out"] for s in sessions if s["out"]]
		days[day] = {"in": sessions[0]["in"], "out": outs[-1] if outs else None, "hours": _hours(sessions)}

	for log in frappe.get_all(
		"Session Log",
		filters={"employee": employee, "log_date": ["between", [start, end]], "status": ["!=", "Rejected"]},
		fields=["log_date", "first_in", "last_out", "day_last_out", "working_hours", "total_working_hours"],
		order_by="log_date asc, session_no desc",  # Session 1 last: it holds the day's totals
	):
		days[getdate(log.log_date)] = {
			"in": log.first_in,
			"out": log.day_last_out or log.last_out,
			"hours": flt(log.total_working_hours) or flt(log.working_hours),
		}

	status = {}
	for row in frappe.get_all(
		"Attendance",
		filters={"employee": employee, "docstatus": 1, "attendance_date": ["between", [start, end]]},
		fields=["attendance_date", "status", "leave_type", "in_time", "out_time", "working_hours"],
	):
		day = getdate(row.attendance_date)
		status[day] = row
		if day not in days:
			days[day] = {"in": row.in_time, "out": row.out_time, "hours": flt(row.working_hours)}

	out = []
	for day in sorted(days, reverse=True):
		times, row = days[day], status.get(day)
		out.append(
			{
				"date": str(day),
				"status": row.status if row else "Pending",
				"leave_type": row.leave_type if row else None,
				"check_in": _iso(times["in"]),
				"check_out": _iso(times["out"]),
				"total_hours": flt(times["hours"], 2),
				"total_hours_text": _hours_text(times["hours"]),
			}
		)
	return out


def _logs(employee, start, end):
	"""IN / OUT punches from `start` to the day after `end` (a night shift's check-out), oldest first."""
	return frappe.get_all(
		CHECKIN,
		filters={
			"employee": employee,
			"log_type": ["in", ["IN", "OUT"]],
			"time": ["between", [f"{start} 00:00:00", f"{frappe.utils.add_days(end, 1)} 23:59:59"]],
		},
		fields=["time", "log_type"],
		order_by="time asc, creation asc",
	)


def _pair(logs, day):
	"""IN - OUT sessions whose check-in is on `day`."""
	sessions, current = [], None
	for log in logs:
		if log.log_type == "IN":
			current = {"in": get_datetime(log.time), "out": None}
			if getdate(log.time) == day:
				sessions.append(current)
		elif current:
			current["out"] = get_datetime(log.time)
			current = None
	return sessions


def _hours(sessions):
	return sum(time_diff_in_hours(s["out"], s["in"]) for s in sessions if s["out"])


def _hours_text(hours):
	minutes = round(flt(hours) * 60)
	return f"{minutes // 60:02d}h {minutes % 60:02d}m"


def _iso(value):
	return get_datetime(value).strftime("%Y-%m-%d %H:%M:%S") if value else None


# -------------------------------------------------------------------------------------------- leave
LEAVE_FIELDS = [
	"name", "employee", "employee_name", "department", "leave_type", "from_date", "to_date", "half_day",
	"half_day_date", "total_leave_days", "description", "status", "docstatus", "posting_date", "leave_approver_name",
]


@frappe.whitelist(methods=["GET"])
def get_leave(limit: int | str = 20) -> dict:
	from hrms.hr.doctype.leave_application.leave_application import get_leave_details

	me = _me()
	details = get_leave_details(me.name, str(getdate()))
	return {
		"balances": [
			{
				"leave_type": leave_type,
				"allocated": flt(row.get("total_leaves")),
				"used": flt(row.get("leaves_taken")),
				"pending": flt(row.get("leaves_pending_approval")),
				"balance": flt(row.get("remaining_leaves")),
			}
			for leave_type, row in details["leave_allocation"].items()
		],
		"leave_types": _leave_types(me, details),
		"requests": _leave_rows({"employee": me.name}, limit),
	}


def _leave_types(me, details):
	from alantech_erp.setup.leave_validation import is_applicable

	names = [*details["leave_allocation"], *details["lwps"]]
	return [n for n in dict.fromkeys(names) if is_applicable(n, me.gender)]


def _leave_rows(filters, limit=20):
	fields = [*LEAVE_FIELDS]
	if frappe.get_meta(LEAVE).has_field("workflow_state"):
		fields.append("workflow_state")
	rows = frappe.get_all(
		LEAVE, filters=filters, fields=fields, order_by="posting_date desc, creation desc", limit=_limit(limit)
	)
	return [_leave_row(r) for r in rows]


def _limit(limit):
	return min(max(cint(limit), 1), MAX_ROWS)


def _leave_row(row):
	return {
		"name": row.name,
		"employee": row.employee,
		"employee_name": row.employee_name,
		"leave_type": row.leave_type,
		"from_date": str(row.from_date),
		"to_date": str(row.to_date),
		"half_day": cint(row.half_day),
		"half_day_date": str(row.half_day_date) if row.half_day_date else None,
		"days": flt(row.total_leave_days),
		"reason": row.description,
		"status": _leave_status(row),
		"stage": row.get("workflow_state") or row.status,  # Pending, Pending HR Approval ...
		"applied_on": str(row.posting_date),
		"approver": row.leave_approver_name,
	}


def _leave_status(row):
	if cint(row.docstatus) == 2 or row.status == "Cancelled":
		return "Cancelled"
	return row.status if row.status in ("Approved", "Rejected") else "Pending"


@frappe.whitelist(methods=["GET"])
def get_leave_days(
	leave_type: str, from_date: str, to_date: str, half_day: int | str = 0, half_day_date: str | None = None
) -> dict:
	"""Days the leave would take, without holidays, and the balance on its first day."""
	from hrms.hr.doctype.leave_application.leave_application import get_leave_balance_on, get_number_of_leave_days

	me = _me()
	start, end = _dates(from_date, to_date)
	days = get_number_of_leave_days(me.name, leave_type, start, end, cint(half_day), half_day_date or start)
	balance = get_leave_balance_on(me.name, leave_type, start, to_date=end, consider_all_leaves_in_the_allocation_period=True)
	return {"days": flt(days), "balance": flt(balance)}


@frappe.whitelist(methods=["POST"])
def apply_leave(
	leave_type: str,
	from_date: str,
	to_date: str,
	reason: str,
	half_day: int | str = 0,
	half_day_date: str | None = None,
) -> dict:
	me = _me()
	if not cstr(reason).strip():
		frappe.throw(_("Please enter a reason."), title=_("Reason Required"))
	start, end = _dates(from_date, to_date)
	doc = frappe.new_doc(LEAVE)
	doc.update(
		{
			"employee": me.name,
			"leave_type": leave_type,
			"from_date": start,
			"to_date": end,
			"half_day": cint(half_day),
			"half_day_date": (half_day_date or start) if cint(half_day) else None,
			"description": cstr(reason).strip(),
			"company": frappe.db.get_value("Employee", me.name, "company"),
			"status": "Open",
		}
	)
	doc.insert()
	return _leave_rows({"name": doc.name})[0]


def _dates(from_date, to_date):
	try:
		start, end = getdate(from_date), getdate(to_date)
	except Exception:
		start = end = None
	if not start or not end:
		frappe.throw(_("Dates must be written as YYYY-MM-DD."))
	if end < start:
		frappe.throw(_("To Date cannot be before From Date."))
	return start, end


# ---------------------------------------------------------------------------------------- approvals
@frappe.whitelist(methods=["GET"])
def get_approvals(status: str = "Pending", limit: int | str = 50) -> dict:
	"""status: Pending (what this user can act on now), Approved, Rejected or All
	(also those waiting for the next approver: can_approve and can_reject are false)."""
	_me()
	if status not in (*STATUSES, "All"):
		frappe.throw(_("Status must be Pending, Approved, Rejected or All."))

	pending = _pending_for_me()
	rows = []
	if status == "Pending":
		rows += _leave_rows({"name": ["in", list(pending) or [""]]}, MAX_ROWS)
	elif status == "All":  # with those now waiting for someone else, such as HR after the manager
		rows += _leave_rows({**_my_team(), "docstatus": 0, "status": "Open"}, limit)
	if status != "Pending":
		wanted = [status] if status != "All" else ["Approved", "Rejected"]
		rows += _leave_rows({**_my_team(), "docstatus": 1, "status": ["in", wanted]}, limit)
	people = {
		e.name: e
		for e in frappe.get_all(
			"Employee",
			filters={"name": ["in", list({r["employee"] for r in rows}) or [""]]},
			fields=["name", "designation", "department", "image"],
		)
	}
	for row in rows:
		person = people.get(row["employee"]) or {}
		row.update({k: person.get(k) for k in ("designation", "department", "image")})
		row["can_approve"] = "Approve" in pending.get(row["name"], ())
		row["can_reject"] = "Reject" in pending.get(row["name"], ())
	return {"pending_count": len(pending), "requests": rows}


def _my_team():
	"""HR Manager sees every employee's requests; an approver those sent to them."""
	return {} if HR_ROLE in frappe.get_roles() else {"leave_approver": frappe.session.user}


def _pending_for_me():
	"""{application: actions this user can take now}, as the workflow allows."""
	out = {}
	for name in frappe.get_all(
		LEAVE, filters={**_my_team(), "docstatus": 0, "status": "Open"}, pluck="name", order_by="creation desc", limit=MAX_ROWS
	):
		actions = _actions(frappe.get_doc(LEAVE, name))
		if actions:
			out[name] = actions
	return out


def _actions(doc):
	if cint(doc.docstatus) != 0 or not doc.has_permission("read"):
		return set()
	if get_workflow_name(LEAVE):
		if not doc.get("workflow_state"):
			return set()
		return {t.action for t in get_transitions(doc)} & {"Approve", "Reject"}
	if doc.leave_approver == frappe.session.user or HR_ROLE in frappe.get_roles():
		return {"Approve", "Reject"}
	return set()


@frappe.whitelist(methods=["POST"])
def approve_leave(name: str, comment: str | None = None) -> dict:
	return _decide(name, "Approve", comment)


@frappe.whitelist(methods=["POST"])
def reject_leave(name: str, comment: str | None = None) -> dict:
	return _decide(name, "Reject", comment)


def _decide(name, action, comment):
	_me()
	doc = frappe.get_doc(LEAVE, name, for_update=True)
	doc.check_permission("read")
	if action not in _actions(doc):
		frappe.throw(
			_("This request is already decided, or it is not waiting for your approval."), title=_("Not Allowed")
		)
	if get_workflow_name(LEAVE):
		doc = apply_workflow(doc, action)
	else:
		doc.status = {"Approve": "Approved", "Reject": "Rejected"}[action]
		doc.submit()
	if cstr(comment).strip():
		doc.add_comment("Comment", frappe.utils.escape_html(cstr(comment).strip()))
	return {**_leave_rows({"name": doc.name})[0], "pending_count": len(_pending_for_me())}


# ------------------------------------------------------------------------------------------ profile
PROFILE = [
	("company", "Company Details", ["company", "department", "designation", "employment_type", "reports_to", "branch",
		"custom_employee_location", "grade"]),
	("contact", "Contact & Communication", ["cell_number", "company_email", "personal_email", "prefered_contact_email",
		"prefered_email"]),
	("personal", "Personal & Identity Details", ["gender", "date_of_birth", "alt_nationality", "alt_aadhaar_number",
		"status", "custom_ref_no", "marital_status", "alt_father_name", "family_background", "blood_group"]),
	("address", "Address", ["current_address", "current_accommodation_type", "permanent_address",
		"permanent_accommodation_type"]),
	("emergency", "Emergency Contact", ["person_to_be_contacted", "emergency_phone_number", "relation"]),
	("documents", "Health Insurance & Passport Details", ["health_insurance_provider", "health_insurance_no",
		"passport_number", "valid_upto", "date_of_issue", "place_of_issue"]),
]


@frappe.whitelist(methods=["GET"])
def get_profile() -> dict:
	me = _me()
	doc = frappe.get_doc("Employee", me.name)
	sections = []
	for key, title, fields in PROFILE:
		rows = []
		for fieldname in fields:
			df = doc.meta.get_field(fieldname)
			if not df:
				continue
			value = doc.get(fieldname)
			row = {
				"field": fieldname,
				"label": _(df.label),
				"value": str(value) if value not in (None, "") else None,
			}
			if fieldname == "reports_to" and value:
				row["text"] = frappe.db.get_value("Employee", value, "employee_name")
			rows.append(row)
		sections.append({"key": key, "title": _(title), "fields": rows})
	return {"employee": _card(me), "sections": sections}


# ------------------------------------------------------------------------------------ notifications
def _unread():
	return frappe.db.count("Notification Log", {"for_user": frappe.session.user, "read": 0})


@frappe.whitelist(methods=["GET"])
def get_notifications(limit: int | str = 20) -> dict:
	_me()
	rows = frappe.get_all(
		"Notification Log",
		filters={"for_user": frappe.session.user},
		fields=["name", "subject", "type", "document_type", "document_name", "read", "creation"],
		order_by="creation desc",
		limit=_limit(limit),
	)
	for row in rows:
		row.subject = strip_html(cstr(row.subject)).strip()
		row.creation = _iso(row.creation)
	return {"unread": _unread(), "notifications": rows}


@frappe.whitelist(methods=["POST"])
def mark_notifications_read(names: list | str | None = None) -> dict:
	"""names: some notifications; without it, all of them."""
	_me()
	if isinstance(names, str):
		names = frappe.parse_json(names) if names.strip().startswith("[") else [names]
	filters = {"for_user": frappe.session.user, "read": 0}
	if names:
		filters["name"] = ["in", [cstr(n) for n in names]]
	for name in frappe.get_all("Notification Log", filters=filters, pluck="name"):
		frappe.db.set_value("Notification Log", name, "read", 1, update_modified=False)
	return {"unread": _unread()}
