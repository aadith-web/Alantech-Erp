# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales & CRM home dashboards: Sales Manager Dashboard and My Sales Dashboard
(ClickUp https://app.clickup.com/t/14yr2e5942j; alantech_erp/api/sales_dashboard.py).

Covers: which dashboard a role gets, the common filters (Salesperson, Branch, Territory, Period),
KPI figures and their list routes, pipeline by stage, bookings vs target, leads, quotations,
team performance, attention, gross profit (only with the Estimation role permission), lost
opportunities, forecast; the executive sees only own / assigned / shared records.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_sales_dashboard

Data: TEST-P13 records (users p13.*@example.com, Employees, Sales Persons, Leads, Opportunities,
Quotations, Sales Orders, Sales Activities, an Estimation), written straight to the database (their
CRM validations are tested elsewhere) and deleted before and after the suite. seed() / cleanup()
are reused by the screenshot script.
"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_months, get_first_day, getdate, now_datetime, today

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.api import sales_dashboard as sd

P = "TEST-P13"
MANAGER = "p13.manager@example.com"
EXEC = "p13.exec@example.com"
OTHER = "p13.other@example.com"
PASSWORD = "P13#Sales-Dash2026"
SP_MANAGER = f"{P} Manager"
SP_EXEC = f"{P} Exec"
TERRITORY = f"{P} Territory"
REASON = f"{P} Price too high"
TARGET = 1200000.0  # for the fiscal year: 1,00,000 a month (no distribution)

DOCTYPES = ("Sales Activity", "Sales Order", "Quotation", "Opportunity", "Lead", "Estimation", "Notification Log")


# ---------------------------------------------------------------------- fixtures
def _raw(doctype, name=None, **values):
	after = {k: values.pop(k) for k in ("owner", "_assign") if values.get(k)}
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.name = name or f"{P}-{frappe.generate_hash(length=8)}"
	doc.db_insert()
	if after:  # db_insert writes the session user as owner and leaves _assign out
		frappe.db.set_value(doctype, doc.name, after, update_modified=False)
	return doc


def _child(doctype, parent, parenttype, parentfield, **values):
	frappe.get_doc({"doctype": doctype, "parent": parent, "parenttype": parenttype, "parentfield": parentfield,
		"name": frappe.generate_hash(length=10), **values}).db_insert()


def _company():
	return frappe.db.get_single_value("Global Defaults", "default_company") or frappe.get_all("Company", pluck="name")[0]


def _fiscal_year():
	from erpnext.accounts.utils import get_fiscal_year

	return get_fiscal_year(today(), company=_company(), as_dict=True).name


def cleanup():
	frappe.set_user("Administrator")
	for dt in DOCTYPES:
		frappe.db.delete(dt, {"name": ["like", f"{P}%"]})
	frappe.db.delete("Notification Log", {"for_user": ["like", "p13.%"]})
	frappe.db.delete("Sales Team", {"parent": ["like", f"{P}%"]})
	frappe.db.delete("Opportunity Lost Reason Detail", {"parent": ["like", f"{P}%"]})
	frappe.db.delete("DocShare", {"user": ["like", "p13.%"]})
	for sp in (SP_EXEC, SP_MANAGER):
		if frappe.db.exists("Sales Person", sp):
			frappe.db.delete("Target Detail", {"parent": sp})
			frappe.delete_doc("Sales Person", sp, ignore_permissions=True, force=True)
	frappe.db.delete("Employee", {"name": ["like", f"{P}%"]})
	for user in frappe.get_all("User", filters={"name": ["like", "p13.%"]}, pluck="name"):
		frappe.delete_doc("User", user, ignore_permissions=True, force=True)
	for dt, name in (("Territory", TERRITORY), ("Opportunity Lost Reason", REASON)):
		if frappe.db.exists(dt, name):
			frappe.delete_doc(dt, name, ignore_permissions=True, force=True)
	frappe.db.commit()


def _user(email, roles, first_name):
	if not frappe.db.exists("User", email):
		frappe.get_doc({
			"doctype": "User", "email": email, "first_name": first_name, "send_welcome_email": 0,
			"new_password": PASSWORD, "roles": [{"role": r} for r in roles if frappe.db.exists("Role", r)],
		}).insert(ignore_permissions=True)
	return email


def _employee(key, user, branch):
	name = f"{P}-EMP-{key}"
	_raw("Employee", name=name, first_name=f"{P} {key}", employee_name=f"{P} {key}", company=_company(),
		status="Active", user_id=user, branch=branch, gender="Male", date_of_birth="1990-01-01",
		date_of_joining="2020-01-01", designation="Sales Engineer" if key == "exec" else "Sales Manager")
	return name


def seed():
	"""Two Sales Persons (manager > exec) with a fiscal-year target, and their sales records."""
	cleanup()
	company = _company()
	t = getdate(today())
	branches = frappe.get_all("Branch", pluck="name", limit=2)
	branch = branches[0] if branches else None

	_user(MANAGER, ["Sales Manager", "Sales User", "Employee"], "P13 Manager")
	_user(EXEC, ["Sales Engineer", "Sales User", "Employee"], "P13 Exec")
	_user(OTHER, ["Sales Engineer", "Sales User", "Employee"], "P13 Other")
	if not frappe.db.exists("Territory", TERRITORY):
		frappe.get_doc({"doctype": "Territory", "territory_name": TERRITORY, "parent_territory": "All Territories"}).insert(
			ignore_permissions=True)
	if not frappe.db.exists("Opportunity Lost Reason", REASON):
		frappe.get_doc({"doctype": "Opportunity Lost Reason", "lost_reason": REASON}).insert(ignore_permissions=True)

	emp_mgr = _employee("mgr", MANAGER, branch)
	emp_exec = _employee("exec", EXEC, branch)
	_employee("other", OTHER, None)
	frappe.get_doc({"doctype": "Sales Person", "sales_person_name": SP_MANAGER, "parent_sales_person": "Sales Team",
		"is_group": 1, "employee": emp_mgr, "enabled": 1}).insert(ignore_permissions=True)
	frappe.get_doc({"doctype": "Sales Person", "sales_person_name": SP_EXEC, "parent_sales_person": SP_MANAGER,
		"is_group": 0, "employee": emp_exec, "enabled": 1}).insert(ignore_permissions=True)
	# no Target Distribution: spread in equal twelfths (sales/forecast.py)
	_child("Target Detail", SP_EXEC, "Sales Person", "targets", fiscal_year=_fiscal_year(), target_amount=TARGET)

	base = dict(company=company, territory=TERRITORY, opportunity_owner=EXEC, alt_sales_person=SP_EXEC,
		opportunity_from="Customer", currency="INR", conversion_rate=1, docstatus=0)
	opp = {}
	for key, stage, amount, prob, closing, status in (
		("A", "Negotiation/Review", 500000, 60, add_days(t, 10), "Open"),
		("B", "Closed Won", 300000, 90, add_days(t, 20), "Quotation"),
		("C", "Qualification", 200000, 10, add_days(t, -5), "Open"),  # closing date passed
		("D", "Proposal/Price Quote", 100000, 30, add_months(t, 2), "Open"),
	):
		opp[key] = _raw("Opportunity", name=f"{P}-OPP-{key}", title=f"{P} Plant {key}", party_name=f"{P} Customer {key}",
			customer_name=f"{P} Customer {key}", sales_stage=stage, opportunity_amount=amount,
			base_opportunity_amount=amount, probability=prob, expected_closing=closing, status=status,
			transaction_date=t, **base)
	frappe.db.sql("update tabOpportunity set modified=%s where name=%s", (add_days(t, -45), opp["D"].name))  # stagnant
	_raw("Opportunity", name=f"{P}-OPP-LOST", title=f"{P} Lost", customer_name=f"{P} Customer L", status="Lost",
		opportunity_amount=150000, base_opportunity_amount=150000, lost_on=t, sales_stage="Closed Lost", **base)
	_child("Opportunity Lost Reason Detail", f"{P}-OPP-LOST", "Opportunity", "lost_reasons", lost_reason=REASON)
	_raw("Opportunity", name=f"{P}-OPP-WON", title=f"{P} Won", customer_name=f"{P} Customer W", status="Converted",
		sales_stage="Closed Won", opportunity_amount=400000, base_opportunity_amount=400000, alt_won_date=t, alt_won_amount=400000,
		alt_forecast_category="Closed", **base)
	# someone else's opportunity: not on the executive's dashboard unless shared
	_raw("Opportunity", name=f"{P}-OPP-OTHER", title=f"{P} Other", customer_name=f"{P} Customer O", status="Open",
		opportunity_amount=999000, base_opportunity_amount=999000, expected_closing=add_days(t, 3),
		**dict(base, opportunity_owner=OTHER, alt_sales_person=None, owner=OTHER))

	_raw("Estimation", name=f"{P}-EST-1", company=company, total_amount=500000, cost_price=470000, profit_amount=30000,
		profit_pct=6.0)
	qbase = dict(company=company, territory=TERRITORY, alt_sales_person=SP_EXEC, owner=EXEC, quotation_to="Customer",
		currency="INR", conversion_rate=1, transaction_date=t)
	_raw("Quotation", name=f"{P}-QTN-1", party_name=f"{P} Customer A", customer_name=f"{P} Customer A", docstatus=1,
		status="Open", workflow_state="Sent to Client", base_net_total=500000, base_grand_total=500000,
		valid_till=add_days(t, 3), alt_estimation=f"{P}-EST-1", **qbase)
	_raw("Quotation", name=f"{P}-QTN-2", party_name=f"{P} Customer B", customer_name=f"{P} Customer B", docstatus=0,
		status="Draft", workflow_state="Pending Manager Approval", base_net_total=300000, base_grand_total=300000,
		valid_till=add_days(t, 30), **qbase)
	_raw("Quotation", name=f"{P}-QTN-3", party_name=f"{P} Customer C", customer_name=f"{P} Customer C", docstatus=0,
		status="Draft", workflow_state="Draft", base_net_total=200000, base_grand_total=200000, **qbase)

	for key, amount, day in (("1", 400000, t), ("2", 100000, get_first_day(t))):
		so = _raw("Sales Order", name=f"{P}-SO-{key}", company=company, territory=TERRITORY, customer=f"{P} Customer W",
			customer_name=f"{P} Customer W", transaction_date=day, delivery_date=add_days(t, 30), docstatus=1,
			status="To Deliver and Bill", base_net_total=amount, base_grand_total=amount, currency="INR",
			conversion_rate=1, owner=EXEC)
		_child("Sales Team", so.name, "Sales Order", "sales_team", sales_person=SP_EXEC, allocated_percentage=100)

	for key, status, assign in (("1", "Open", None), ("2", "Open", f'["{EXEC}"]'), ("3", "Converted", f'["{EXEC}"]')):
		_raw("Lead", name=f"{P}-LEAD-{key}", lead_name=f"{P} Lead {key}", company_name=f"{P} Co {key}", company=company,
			territory=TERRITORY, lead_owner=EXEC, status=status, qualification_status="Unqualified", _assign=assign)

	now = now_datetime()
	for key, kind, when, subject in (
		("TODAY", "Call", now.replace(hour=11, minute=0, second=0, microsecond=0), "Proposal status"),
		("LATE", "Meeting", add_days(now, -3), "Technical clarification"),
		("SOON", "Meeting", add_days(now, 2), "Site visit"),
	):
		_raw("Sales Activity", name=f"{P}-ACT-{key}", activity_type=kind, subject=subject, status="Open",
			activity_owner=EXEC, owner=EXEC, activity_date=when, reference_doctype="Opportunity",
			reference_name=f"{P}-OPP-A" if key != "LATE" else f"{P}-OPP-C", party_name=f"{P} Customer A")

	_raw("Notification Log", name=f"{P}-NOTIF-1", for_user=EXEC, subject="New lead assigned to you", type="Assignment",
		document_type="Lead", document_name=f"{P}-LEAD-2", read=0)
	frappe.db.commit()


# ---------------------------------------------------------------------- unit tests
class TestSalesDashboardPeriods(UnitTestCase):
	def test_period_bounds(self):
		with patch.object(sd, "today", return_value="2026-11-15"), patch.object(
			sd, "_fiscal_year", return_value=(getdate("2026-04-01"), getdate("2027-03-31"))
		):
			self.assertEqual(sd.period_bounds("this_month"), (getdate("2026-11-01"), getdate("2026-11-30")))
			self.assertEqual(sd.period_bounds("last_month"), (getdate("2026-10-01"), getdate("2026-10-31")))
			self.assertEqual(sd.period_bounds("this_quarter"), (getdate("2026-10-01"), getdate("2026-12-31")))
			self.assertEqual(sd.period_bounds("this_fy"), (getdate("2026-04-01"), getdate("2027-03-31")))
			self.assertEqual(sd.period_bounds("last_fy"), (getdate("2025-04-01"), getdate("2026-03-31")))
			self.assertEqual(sd.period_bounds("custom", "2026-06-30", "2026-06-01"), (getdate("2026-06-01"), getdate("2026-06-30")))
			self.assertEqual(sd.period_bounds("custom"), (getdate("2026-04-01"), getdate("2027-03-31")))  # no dates: FY

	def test_rate(self):
		self.assertEqual(sd._rate(1, 1), 50.0)
		self.assertEqual(sd._rate(0, 0), 0.0)


# ---------------------------------------------------------------------- integration tests
class TestSalesDashboard(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		seed()

	@classmethod
	def tearDownClass(cls):
		cleanup()
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.alt_visible_users = {}
		frappe.local.alt_sales_person_of_user = {}

	def manager(self, **filters):
		frappe.set_user(MANAGER)
		frappe.local.alt_sales_person_of_user = {}
		return sd.get_sales_dashboard(sales_person=filters.pop("sales_person", SP_MANAGER), **filters)

	def executive(self, **filters):
		frappe.set_user(EXEC)
		frappe.local.alt_sales_person_of_user = {}
		return sd.get_sales_dashboard(**filters)

	def test_01_view_by_role(self):
		self.assertEqual(self.manager()["view"], "manager")
		d = self.executive()
		self.assertEqual(d["view"], "executive")
		self.assertEqual(d["filters"]["sales_person"], SP_EXEC)  # fixed to their own
		self.assertEqual([o["value"] for o in d["options"]["sales_persons"]], [SP_EXEC])

	def test_02_manager_kpis_and_routes(self):
		d = self.manager()
		k = d["kpis"]
		self.assertEqual(k["open_opportunities"]["count"], 4)
		self.assertEqual(k["open_opportunities"]["value"], 1100000)
		self.assertEqual(k["open_opportunities"]["route"][:2], ["List", "Opportunity"])
		self.assertEqual(k["open_opportunities"]["route"][2]["alt_sales_person"][0], "in")
		self.assertEqual(k["open_quotations"]["count"], 1)
		self.assertEqual(k["sales_orders"]["count"], 2)
		self.assertEqual(k["booked"]["value"], 500000)
		self.assertAlmostEqual(k["target"]["value"], TARGET, delta=1)
		self.assertAlmostEqual(k["target"]["pct"], 41.7, delta=0.1)
		p = d["pipeline"]
		self.assertAlmostEqual(p["weighted"], 500000 * 0.6 + 300000 * 0.9 + 200000 * 0.1 + 100000 * 0.3)
		# Zoho CRM's funnel: its stages in its order, each with the Deals in it now, also one without Deals
		from alantech_erp.sales import FUNNEL_STAGES

		self.assertEqual([s["stage"] for s in p["stages"]], list(FUNNEL_STAGES))
		counts = {s["stage"]: (s["count"], s["value"]) for s in p["stages"]}
		self.assertEqual((counts["Qualification"], counts["Proposal/Price Quote"], counts["Negotiation/Review"]),
			((1, 200000), (1, 100000), (1, 500000)))
		self.assertEqual((counts["Closed Won"][0], counts["Revised required"][0]), (2, 0))
		self.assertEqual(p["total"], 1500000)  # open and won, not the lost ones
		self.assertEqual(p["stages"][5]["route"][2]["sales_stage"], "Negotiation/Review")
		self.assertEqual(p["stages"][8]["route"][2]["sales_stage"], "Closed-Lost to Competition")
		self.assertEqual(d["bookings"][-1]["booked"], 500000)
		self.assertAlmostEqual(d["bookings"][-1]["target"], TARGET, delta=1)

	def test_03_manager_sections(self):
		d = self.manager()
		self.assertEqual(d["leads"]["new"]["count"], 3)
		self.assertEqual(d["leads"]["unassigned"]["count"], 1)
		self.assertEqual(d["leads"]["overdue_follow_ups"]["count"], 1)
		self.assertEqual(d["leads"]["converted"]["count"], 1)
		q = d["quotations"]
		self.assertEqual((q["submitted"]["count"], q["pending"]["count"], q["expiring"]["count"]), (1, 1, 1))
		team = {r["sales_person"]: r for r in d["team"]["rows"]}
		self.assertEqual(team[SP_EXEC]["booked"], 500000)
		self.assertEqual(team[SP_EXEC]["orders"], 2)
		self.assertEqual(team[SP_EXEC]["opportunities"], 4)
		self.assertEqual(team[SP_EXEC]["conversion_pct"], 50.0)  # 1 won, 1 lost
		self.assertEqual(team[SP_EXEC]["gross_profit"], 30000)
		counts = {c["key"]: c["count"] for c in d["attention"]["counts"]}
		self.assertEqual(counts["stagnant"], 1)
		self.assertEqual(counts["overdue_closure"], 1)
		self.assertEqual(counts["overdue_activities"], 1)
		self.assertEqual(counts["pending_approval"], 1)
		gp = d["gross_profit"]
		self.assertEqual(gp["low_margin_count"], 1)
		self.assertEqual(gp["estimated_profit"], 30000)
		self.assertEqual(d["lost"]["value"], 150000)
		self.assertEqual(d["lost"]["reasons"][0]["reason"], REASON)
		self.assertEqual(len(d["forecast"]), 3)
		# every open opportunity closes this month or in the next two (C's date has passed this month,
		# unless today is the 1st to 5th: then it is last month)
		expected = 1100000 if getdate(add_days(today(), -5)).month == getdate(today()).month else 900000
		self.assertEqual(sum(f["value"] for f in d["forecast"]), expected)
		self.assertEqual(len(d["follow_ups"]["rows"]), 2)  # today and in 2 days

	def test_04_filters(self):
		self.assertEqual(self.manager(territory="All Territories")["kpis"]["open_opportunities"]["count"], 0)
		self.assertEqual(self.manager(territory=TERRITORY)["kpis"]["open_opportunities"]["count"], 4)
		self.assertEqual(self.manager(period="last_fy")["kpis"]["sales_orders"]["count"], 0)
		branch = frappe.db.get_value("Employee", f"{P}-EMP-exec", "branch")
		if branch:
			self.assertEqual(self.manager(branch=branch)["kpis"]["open_opportunities"]["count"], 4)
		other = frappe.get_all("Branch", filters={"name": ["!=", branch or ""]}, pluck="name", limit=1)
		if other:
			self.assertEqual(self.manager(branch=other[0])["kpis"]["open_opportunities"]["count"], 0)

	def test_09_funnel_groups(self):
		"""Lost on the Deal itself counts as Closed Lost; a stage somebody added comes last."""
		deal = lambda stage, status="Open": frappe._dict(name="X", sales_stage=stage, status=status, base_opportunity_amount=10)
		with patch.object(sd, "route", side_effect=lambda ctx, dt, filters, names: filters):
			out = {s["stage"]: s for s in sd._funnel(frappe._dict(), [
				deal("Qualification"), deal("Qualification", "Lost"), deal("Cancelled", "Lost"), deal("Own Stage"), deal(None)])}
		self.assertEqual({k: v["count"] for k, v in out.items() if v["count"]},
			{"Qualification": 1, "Closed Lost": 1, "Cancelled": 1, "Own Stage": 1, "No Stage": 1})
		self.assertEqual(list(out)[-2:], ["Own Stage", "No Stage"])
		self.assertEqual(sd._funnel(frappe._dict(), []), [])

	def test_08_sales_revenue(self):
		"""Year to date and the share of everybody's orders, the same whatever the Reporting Period."""
		start = sd._fiscal_year(getdate(today()))[0]
		in_year = {"docstatus": 1, "transaction_date": ["between", [str(start), today()]]}
		before = sum(frappe.get_all("Sales Order", filters=in_year, pluck="base_net_total"))  # the 500000 of the exec, and others
		company = _company()
		values = dict(company=company, territory=TERRITORY, customer=f"{P} Customer W", customer_name=f"{P} Customer W",
			transaction_date=today(), docstatus=1, status="To Deliver and Bill", currency="INR", conversion_rate=1)
		names = [f"{P}-SO-R1", f"{P}-SO-R2"]
		self.addCleanup(lambda: [frappe.db.delete("Sales Order", {"name": n}) or frappe.db.delete("Sales Team", {"parent": n}) for n in names])
		# shared half and half with the manager; and one the exec only entered, sold by the manager
		_raw("Sales Order", name=names[0], base_net_total=200000, owner=OTHER, **values)
		_child("Sales Team", names[0], "Sales Order", "sales_team", sales_person=SP_EXEC, allocated_percentage=50)
		_child("Sales Team", names[0], "Sales Order", "sales_team", sales_person=SP_MANAGER, allocated_percentage=50)
		_raw("Sales Order", name=names[1], base_net_total=300000, owner=EXEC, **values)
		_child("Sales Team", names[1], "Sales Order", "sales_team", sales_person=SP_MANAGER, allocated_percentage=100)
		total = before + 500000
		for period in ("this_fy", "last_fy"):
			mine = self.executive(period=period)["kpis"]["revenue"]
			self.assertEqual((mine["value"], mine["count"]), (600000, 3))
			self.assertEqual(mine["pct"], round(600000 * 100 / total, 1))
		picked = self.manager(sales_person=SP_EXEC)["kpis"]["revenue"]
		self.assertEqual((picked["value"], picked["pct"]), (600000, mine["pct"]))
		self.assertEqual(self.manager()["kpis"]["revenue"]["value"], 1000000)

	def test_05_executive_sees_own_records_only(self):
		d = self.executive()
		self.assertEqual(d["kpis"]["pipeline"]["count"], 4)  # not the other user's opportunity
		self.assertEqual(sum(s["count"] for s in d["pipeline"]["stages"][:7]), 5)  # open and won
		self.assertEqual(len(d["pipeline"]["stages"][5]["route"][2]["name"][1]), 1)  # the Deals counted there
		self.assertEqual(d["kpis"]["confirmed"]["value"], 500000)
		self.assertAlmostEqual(d["kpis"]["target"]["value"], TARGET, delta=1)
		self.assertEqual(d["kpis"]["follow_ups"]["today"], 1)
		self.assertEqual(d["kpis"]["follow_ups"]["overdue"], 1)
		self.assertEqual(d["overdue"]["rows"][0]["days_overdue"], 3)
		self.assertEqual(d["expiring"]["total"], 1)
		self.assertEqual(d["leads"]["assigned"]["count"], 1)
		self.assertEqual(d["notifications"]["rows"][0]["subject"], "New lead assigned to you")
		groups = {g["key"]: g["count"] for g in d["quotations"]["groups"]}
		self.assertEqual((groups["submitted"], groups["pending"], groups["preparation"]), (1, 1, 1))
		route = d["kpis"]["pipeline"]["route"]
		self.assertEqual(route[2]["name"][0], "in")
		self.assertNotIn(f"{P}-OPP-OTHER", route[2]["name"][1])

		frappe.set_user("Administrator")
		frappe.share.add("Opportunity", f"{P}-OPP-OTHER", EXEC, read=1, notify=0)
		try:
			self.assertEqual(self.executive()["kpis"]["pipeline"]["count"], 5)  # shared with them
		finally:
			frappe.set_user("Administrator")
			frappe.share.remove("Opportunity", f"{P}-OPP-OTHER", EXEC)

	def test_06_margin_follows_role_permission(self):
		self.assertTrue(sd.can_see_margin(MANAGER))
		self.assertTrue(self.manager()["can_see_margin"])
		with patch("frappe.permissions.get_role_permissions", return_value={"read": 0}):
			self.assertFalse(sd.can_see_margin(MANAGER))  # no role reads Estimation
		with patch.object(sd, "can_see_margin", return_value=False):
			d = self.manager()
		self.assertFalse(d["can_see_margin"])
		self.assertIsNone(d["gross_profit"])
		self.assertNotIn("gross_profit", d["team"]["rows"][0])

	def test_07_manager_cannot_pick_someone_outside_their_team(self):
		frappe.set_user("Administrator")
		outside = frappe.get_all("Sales Person", filters={"name": ["not in", [SP_MANAGER, SP_EXEC, "Sales Team"]], "is_group": 0},
			pluck="name", limit=1)
		if not outside:
			self.skipTest("no Sales Person outside the test team")
		with self.assertRaises(frappe.PermissionError):
			self.manager(sales_person=outside[0])
