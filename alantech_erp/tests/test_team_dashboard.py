# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Self Service > My Team: Department Manager Dashboard
(ClickUp https://app.clickup.com/t/14yr2e5942j; employee_self_service/team_dashboard.py).

Covers: who is a team manager (Reports To), the My Team sidebar item and frappe.boot.alantech_team,
the team (direct / all levels, department filter), KPIs (team, present today incl. check-in only,
on leave, absent without leave, documents expiring), pending approvals, on leave today with the
return date, upcoming leave, attendance exceptions, the leave calendar with overlaps, holidays
(incl. the list continuing after the team list ends), milestones, and list links only where the
manager's list shows the records.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_team_dashboard

Data: TEST-P14 records (users p14.*@example.com, Employees, two Holiday Lists, Attendance, Leave
Applications, Attendance Request, Expense Claim, Overtime Log, Document, Session Log, Employee
Checkin), written straight to the database (their own validations are tested elsewhere) and deleted
before and after the suite.
"""

import frappe
from frappe.utils import add_days, add_years, getdate, today

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.employee_self_service import team_dashboard as td

P = "TEST-P14"
MANAGER = "p14.manager@example.com"
LEAD = "p14.lead@example.com"
MEMBER = "p14.member@example.com"
SOLO = "p14.solo@example.com"
PASSWORD = "P14#Team-Dash2026"
HOLIDAYS = f"{P} Holidays"
HOLIDAYS_NEXT = f"{P} Holidays Next"

DOCTYPES = ("Attendance", "Leave Application", "Attendance Request", "Expense Claim", "Overtime Log", "Document",
            "Session Log", "Employee Checkin")


def _raw(doctype, name=None, **values):
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.name = name or f"{P}-{frappe.generate_hash(length=8)}"
	doc.db_insert()
	return doc


def _company():
	return frappe.db.get_single_value("Global Defaults", "default_company") or frappe.get_all("Company", pluck="name")[0]


def cleanup():
	frappe.set_user("Administrator")
	for dt in DOCTYPES:
		frappe.db.delete(dt, {"name": ["like", f"{P}%"]})
	frappe.db.delete("Holiday", {"parent": ["in", [HOLIDAYS, HOLIDAYS_NEXT]]})
	frappe.db.delete("Holiday List", {"name": ["in", [HOLIDAYS, HOLIDAYS_NEXT]]})
	frappe.db.delete("Employee", {"name": ["like", f"{P}%"]})
	for user in frappe.get_all("User", filters={"name": ["like", "p14.%"]}, pluck="name"):
		frappe.delete_doc("User", user, ignore_permissions=True, force=True)
	frappe.db.commit()


def _user(email, roles, first_name):
	frappe.get_doc({
		"doctype": "User", "email": email, "first_name": first_name, "send_welcome_email": 0, "new_password": PASSWORD,
		"roles": [{"role": r} for r in roles if frappe.db.exists("Role", r)],
	}).insert(ignore_permissions=True)
	return email


class Seed:
	"""manager <- lead <- (w1, w2); manager <- (m1 member user, m2); solo has nobody."""

	def __init__(self):
		cleanup()
		self.t = t = getdate(today())
		self.company = _company()
		depts = frappe.get_all("Department", {"is_group": 0}, pluck="name", limit=2)
		self.dept_a = depts[0] if depts else None
		self.dept_b = depts[1] if len(depts) > 1 else None
		types = frappe.get_all("Leave Type", pluck="name", limit=2)
		self.lt1, self.lt2 = types[0], types[-1]

		# holiday lists: one ending 20 days from now (holiday in 3 days), its continuation (holiday in 25 days)
		_raw("Holiday List", name=HOLIDAYS, holiday_list_name=HOLIDAYS, from_date=add_days(t, -90), to_date=add_days(t, 20))
		_raw("Holiday List", name=HOLIDAYS_NEXT, holiday_list_name=HOLIDAYS_NEXT, from_date=add_days(t, 21),
		     to_date=add_days(t, 200))
		self.holiday = add_days(t, 3)
		self.holiday_next = add_days(t, 25)
		for parent, day, desc in ((HOLIDAYS, self.holiday, f"{P} Feast"), (HOLIDAYS_NEXT, self.holiday_next, f"{P} New Year")):
			frappe.get_doc({"doctype": "Holiday", "parent": parent, "parenttype": "Holiday List", "parentfield": "holidays",
			                "name": frappe.generate_hash(length=10), "holiday_date": day, "description": desc,
			                "weekly_off": 0}).db_insert()

		_user(MANAGER, ["Employee", "Leave Approver"], "P14 Manager")
		_user(LEAD, ["Employee", "Leave Approver"], "P14 Lead")
		_user(MEMBER, ["Employee"], "P14 Member")
		_user(SOLO, ["Employee"], "P14 Solo")
		self.mgr = self.emp("mgr", MANAGER, None, self.dept_a)
		self.lead = self.emp("lead", LEAD, self.mgr, self.dept_a)
		self.m1 = self.emp("m1", MEMBER, self.mgr, self.dept_a,
		                   scheduled_confirmation_date=add_days(t, 10), date_of_birth=add_years(add_days(t, 2), -30))
		self.m2 = self.emp("m2", None, self.mgr, self.dept_b, contract_end_date=add_days(t, 15),
		                   date_of_joining=add_years(add_days(t, 5), -3))
		self.w1 = self.emp("w1", None, self.lead, self.dept_a)
		self.w2 = self.emp("w2", None, self.lead, self.dept_b)
		self.solo = self.emp("solo", SOLO, None, self.dept_a)
		self.emp("left", None, self.mgr, self.dept_a, status="Left")

		# today: m1 attendance Present (late), lead checked in only, w1 on approved leave, w2 absent (no leave)
		self.att(self.m1, t, "Present", late_entry=1, in_time=f"{t} 09:42:00")
		_raw("Employee Checkin", employee=self.lead, time=f"{t} 08:55:00", log_type="IN")
		self.att(self.w2, t, "Absent")
		self.att(self.w2, add_days(t, -1), "Absent")
		self.att(self.w2, add_days(t, -2), "Present", early_exit=1, out_time=f"{add_days(t, -2)} 15:10:00")
		# m2 absent yesterday but with an open leave application: not unexplained
		self.att(self.m2, add_days(t, -1), "Absent")
		self.leave(self.m2, add_days(t, -1), add_days(t, -1), "Open", 0)
		# w1: approved leave yesterday..tomorrow+1; the day after ends is the holiday -> returns day after
		self.leave_w1 = self.leave(self.w1, add_days(t, -1), add_days(t, 2), "Approved", 1, days=4)
		# upcoming: m1 requested (approver: manager), w2 approved; both overlap on t+6
		self.leave(self.m1, add_days(t, 6), add_days(t, 7), "Open", 0, approver=MANAGER, days=2)
		self.leave(self.w2, add_days(t, 5), add_days(t, 6), "Approved", 1, days=2)
		# other pending requests of the team
		_raw("Attendance Request", employee=self.w1, company=self.company, from_date=t, to_date=t, reason="On Duty", docstatus=0)
		_raw("Expense Claim", employee=self.m2, company=self.company, posting_date=t, approval_status="Draft", docstatus=0)
		_raw("Overtime Log", employee=self.w2, overtime_date=add_days(t, -2), overtime_hours=2, docstatus=0)
		# documents: one expiring in 9 days, one rejected (ignored), one far away (ignored)
		for days, status in ((9, "Approved"), (5, "Rejected"), (90, "Approved")):
			_raw("Document", employee=self.m1, document_type=f"{P} Passport", expiry_date=add_days(t, days),
			     approval_status=status, reference_doctype="Employee", reference_name=self.m1)
		_raw("Session Log", employee=self.w1, company=self.company, log_date=add_days(t, -3), attendance_status="Present",
		     status="Draft", missing_checkout=1)
		frappe.db.commit()

	def emp(self, key, user, reports_to, department, status="Active", **extra):
		name = f"{P}-EMP-{key}"
		values = dict(first_name=f"{P} {key}", employee_name=f"{P} {key}", company=self.company, status=status,
		              user_id=user, reports_to=reports_to, department=department, holiday_list=HOLIDAYS, gender="Male",
		              date_of_birth=add_years(add_days(self.t, 120), -35), date_of_joining=add_days(self.t, -200))
		values.update(extra)
		_raw("Employee", name=name, **values)
		return name

	def att(self, employee, day, status, **extra):
		return _raw("Attendance", employee=employee, attendance_date=day, status=status, company=self.company,
		            docstatus=1, **extra)

	def leave(self, employee, start, end, status, docstatus, approver=None, days=1):
		return _raw("Leave Application", employee=employee, leave_type=self.lt1, from_date=start, to_date=end,
		            status=status, docstatus=docstatus, company=self.company, leave_approver=approver,
		            total_leave_days=days, posting_date=self.t)


class TestTeamDashboardUnit(UnitTestCase):
	def test_next_anniversary(self):
		t = getdate("2026-12-11")
		self.assertEqual(td._next_anniversary("1990-12-20", t), getdate("2026-12-20"))
		self.assertEqual(td._next_anniversary("1990-01-05", t), getdate("2027-01-05"))
		self.assertEqual(td._next_anniversary("1992-02-29", getdate("2027-02-01")), getdate("2027-02-28"))
		# work anniversary: never the joining year itself
		self.assertEqual(td._next_anniversary("2026-12-20", t, years_min=1), getdate("2027-12-20"))
		self.assertIsNone(td._next_anniversary(None, t))

	def test_month_and_pct(self):
		self.assertEqual(td._month("2026-02"), (getdate("2026-02-01"), getdate("2026-02-28")))
		start, end = td._month("not-a-month")
		self.assertEqual(start.day, 1)
		self.assertEqual(td._pct(1, 3), 33)
		self.assertEqual(td._pct(5, 0), 0)


class TestTeamDashboard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.s = Seed()

	@classmethod
	def tearDownClass(cls):
		cleanup()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")

	def dash(self, user=MANAGER, **kw):
		frappe.set_user(user)
		return td.get_team_dashboard(**kw)

	def test_01_team_and_manager(self):
		s = self.s
		self.assertCountEqual(td.team_ids(s.mgr), [s.lead, s.m1, s.m2, s.w1, s.w2])  # Left employee not counted
		self.assertCountEqual(td.team_ids(s.mgr, all_levels=False), [s.lead, s.m1, s.m2])
		self.assertTrue(td.is_team_manager(MANAGER))
		self.assertTrue(td.is_team_manager(LEAD))
		self.assertFalse(td.is_team_manager(MEMBER))
		self.assertFalse(td.is_team_manager(SOLO))

	def test_02_menu_and_refusal(self):
		def boot(user):
			frappe.set_user(user)
			b = frappe._dict(module_sidebars={td.SIDEBAR: {"items": [{"label": "Dashboard", "link_to": "ess-dashboard"},
			                                                         {"label": "My Team", "link_to": td.PAGE}]}})
			td.extend_bootinfo(b)
			return b

		b = boot(MANAGER)
		self.assertEqual([i["label"] for i in b.module_sidebars[td.SIDEBAR]["items"]], ["Dashboard", "My Team"])
		self.assertEqual(len(b.alantech_team), 5)
		b = boot(MEMBER)
		self.assertEqual([i["label"] for i in b.module_sidebars[td.SIDEBAR]["items"]], ["Dashboard"])
		self.assertEqual(b.alantech_team, [])
		frappe.set_user(SOLO)
		with self.assertRaises(td.NotATeamManagerError):
			td.get_team_dashboard()
		# the sidebar ships the item and the page exists
		self.assertTrue(frappe.db.exists("Page", td.PAGE))
		self.assertIn(td.PAGE, [i.link_to for i in frappe.get_doc("Sidebar", td.SIDEBAR).items])

	def test_03_kpis(self):
		k = self.dash()["kpis"]
		self.assertEqual(k["team"]["value"], 5)
		self.assertEqual(k["team"]["direct"], 3)
		self.assertEqual(k["present"]["value"], 2)  # m1 (attendance) + lead (check-in only)
		self.assertEqual(k["present"]["pct"], 40)
		self.assertEqual(k["on_leave"]["value"], 1)  # w1
		self.assertEqual(k["unexplained"]["value"], 1)  # w2; m2's absence is covered by an open leave
		self.assertEqual(k["documents"]["value"], 1)  # rejected and far-away documents ignored

	def test_04_approvals(self):
		a = {r["key"]: r for r in self.dash()["approvals"]["rows"]}
		self.assertEqual(a["leave"]["count"], 2)  # m1 (to manager) and m2 open
		self.assertEqual(a["leave"]["mine"], 1)
		self.assertEqual(a["attendance"]["count"], 1)
		self.assertEqual(a["overtime"]["count"], 1)
		self.assertEqual(a["expense"]["count"], 1)

	def test_05_leave_sections(self):
		s, d = self.s, self.dash()
		row = d["on_leave"]["rows"][0]
		self.assertEqual(row["employee"], s.w1)
		# leave ends t+2, t+3 is a holiday -> back on t+4
		self.assertEqual(row["returns"], str(add_days(s.t, 4)))
		self.assertEqual(d["unexplained"]["rows"][0]["employee"], s.w2)
		self.assertEqual(d["unexplained"]["rows"][0]["days"], 2)
		self.assertEqual(d["unexplained"]["rows"][0]["last_present"], str(add_days(s.t, -2)))
		up = d["upcoming_leave"]
		self.assertEqual((up["approved"], up["requested"]), (1, 1))

	def test_06_calendar(self):
		s = self.s
		month = str(add_days(s.t, 6))[:7]
		cal = self.dash(month=month)["calendar"]
		day = str(add_days(s.t, 6))
		idx = [x["date"] for x in cal["days"]].index(day)
		self.assertEqual(cal["away"][idx], 2)
		self.assertIn(day, [o["date"] for o in cal["overlaps"]])
		cells = {r["employee"]: r["cells"][idx] for r in cal["rows"]}
		self.assertEqual(cells[s.m1], "R")
		self.assertEqual(cells[s.w2], "A")

	def test_07_exceptions_milestones_holidays(self):
		s = self.s
		d = self.dash(month=str(s.t)[:7])
		counts = d["exceptions"]["counts"]
		self.assertGreaterEqual(counts["late"], 1)
		if str(add_days(s.t, -2))[:7] == str(s.t)[:7]:
			self.assertGreaterEqual(counts["early"], 1)
		if str(add_days(s.t, -3))[:7] == str(s.t)[:7]:
			self.assertEqual(counts["missing"], 1)
		m = d["milestones"]["tiles"]
		self.assertEqual(m["confirmations"], 1)  # m1
		self.assertEqual(m["contracts"], 1)  # m2
		self.assertEqual(m["birthdays"], 1)  # m1
		self.assertEqual(m["anniversaries"], 1)  # m2, 3 years
		names = [h["name"] for h in d["holidays"]["rows"]]
		self.assertIn(f"{P} Feast", names)
		self.assertIn(f"{P} New Year", names)  # from the list continuing the team's list

	def test_08_filters_and_routes(self):
		s = self.s
		direct = self.dash(scope="direct")
		self.assertEqual(direct["kpis"]["team"]["value"], 3)
		if s.dept_b:
			only_b = self.dash(department=s.dept_b)
			self.assertEqual(only_b["kpis"]["team"]["value"], 2)  # m2, w2
		d = self.dash()
		# Session Log: the manager's own list shows only their own logs -> no link
		self.assertIsNone(d["exceptions"]["routes"]["missing"])
		frappe.set_user(MANAGER)
		if frappe.has_permission("Attendance", "read"):
			route = d["kpis"]["present"]["route"]
			if route:
				self.assertEqual(route[:2], ["List", "Attendance"])
				self.assertCountEqual(route[2]["employee"][1], [s.lead, s.m1, s.m2, s.w1, s.w2])
		# the lead sees only their own two
		self.assertEqual(self.dash(user=LEAD)["kpis"]["team"]["value"], 2)
