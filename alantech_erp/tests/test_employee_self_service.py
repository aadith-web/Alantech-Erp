# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Self Service portal: its own sidebar, landing workspace, my-profile page, "my" number
cards and the boot values they read (alantech_erp/employee_self_service, setup/employee_self_service.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_employee_self_service
"""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from frappe.utils import add_days, date_diff, flt, get_first_day, today

from alantech_erp.employee_self_service import dashboard
from alantech_erp.employee_self_service.boot import extend_bootinfo
from alantech_erp.setup import employee_self_service as ess

SHELL = "Employee Self Service"
SLUG = "employee-self-service"
MENU = [
	"Dashboard", "My Team", "My Profile", "Attendance", "Leaves", "Expense Claims", "Documents", "Uniform Requests",
	"Payroll", "Training", "Performance", "HR Policies", "Announcements", "Self Service", "Apply Leave", "Submit Expense",
	"Update Profile", "Upload Document", "Request Uniform",
]


class TestEmployeeSelfService(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ess.execute()

	def tearDown(self):
		frappe.set_user("Administrator")

	def items(self):
		return frappe.get_doc("Sidebar", SHELL).items

	def test_sidebar_matches_portal_menu(self):
		self.assertEqual([i.label for i in self.items()], MENU)
		self.assertEqual(frappe.db.get_value("Sidebar", SHELL, "module"), SHELL)

	def test_every_link_resolves(self):
		for item in self.items():
			if item.type != "Link" or item.link_type == "URL":
				continue
			with self.subTest(item=item.label):
				self.assertTrue(frappe.db.exists(item.link_type, item.link_to), f"{item.link_type} {item.link_to}")

	def test_new_record_links_stay_in_the_portal(self):
		"""A URL row names the ESS shell, and its DocType is listed, so the sidebar stays on screen."""
		listed = {i.link_to for i in self.items() if i.link_type == "DocType"}
		for item in self.items():
			if item.link_type != "URL":
				continue
			with self.subTest(item=item.label):
				parts = item.url.strip("/").split("/")
				self.assertEqual(parts[:2], ["desk", SLUG])
				self.assertEqual(parts[-1], "new")
				doctype = frappe.unscrub(parts[2]).title()
				self.assertIn(doctype, listed)

	def test_workspace_opens_in_portal_shell(self):
		ws = frappe.get_doc("Workspace", SHELL)
		self.assertEqual((ws.module, ws.public), (SHELL, 1))
		self.assertEqual({c.number_card_name for c in ws.number_cards}, set(ess.CARDS))
		self.assertTrue(all(frappe.db.exists("Number Card", c) for c in ess.CARDS))

	def test_cards_count_only_my_records(self):
		for name in ess.CARDS:
			with self.subTest(card=name):
				dynamic = json.loads(frappe.db.get_value("Number Card", name, "dynamic_filters_json"))
				self.assertIn(["employee", "=", ess.ME], [f[1:] for f in dynamic])

	def test_boot_gives_signed_in_employee(self):
		row = frappe.db.get_value(
			"Employee", {"status": "Active", "user_id": ("is", "set")}, ["name", "user_id", "designation"], as_dict=True
		)
		if not row:
			self.skipTest("needs an active Employee with a user")
		frappe.set_user(row.user_id)
		boot = frappe._dict()
		extend_bootinfo(boot)
		self.assertEqual(boot.alantech_employee, row.name)
		self.assertEqual(boot.alantech_designation, row.designation or "")

	def test_boot_empty_without_employee(self):
		boot = frappe._dict()
		extend_bootinfo(boot)  # Administrator
		self.assertEqual((boot.alantech_employee, boot.alantech_designation), ("", ""))

	def test_my_profile_page_open_to_all_desk_users(self):
		page = frappe.get_doc("Page", "my-profile")
		self.assertEqual(page.module, SHELL)
		self.assertFalse(page.roles)

	def test_my_profile_opens_own_record(self):
		"""The row links Employee (keeps the form in the portal); ess_my_profile.js swaps the list
		for the user's own record, and it ships in the desk bundle."""
		row = next(i for i in self.items() if i.label == "My Profile")
		self.assertEqual((row.link_type, row.link_to), ("DocType", "Employee"))
		bundle = frappe.get_app_path("alantech_erp", "public", "js", "alantech_desk_bundle.js")
		with open(bundle) as f:
			self.assertIn("ess_my_profile.js", f.read())

	def test_portal_lists_filter_own_records(self):
		"""ess_own_records.js ships in the desk bundle, and every personal DocType in the sidebar has
		the employee link it filters on (or, Training Event, an attendees table with one)."""
		bundle = frappe.get_app_path("alantech_erp", "public", "js", "alantech_desk_bundle.js")
		with open(bundle) as f:
			self.assertIn("ess_own_records.js", f.read())
		for doctype in ("Attendance", "Leave Application", "Expense Claim", "Document", "Salary Slip", "Appraisal"):
			with self.subTest(doctype=doctype):
				df = frappe.get_meta(doctype).get_field("employee")
				self.assertEqual((df.fieldtype, df.options), ("Link", "Employee"))
		tables = [df.options for df in frappe.get_meta("Training Event").get_table_fields()]
		self.assertTrue(any(frappe.get_meta(t).get_field("employee") for t in tables))


class TestPortalCompanyPolicies(IntegrationTestCase):
	"""HR Policies page (employee_self_service/page/employee_policies, api.get_my_policies)."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.emp = frappe.db.get_value(
			"Employee",
			{"status": "Active", "user_id": ("is", "set"), "department": ("is", "set")},
			["name", "user_id", "department"],
			as_dict=True,
		)
		if not self.emp:
			self.skipTest("needs an active Employee with a user and a department")
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")
		if not frappe.db.exists("Policy Category", "P-ESS Leave"):
			frappe.get_doc(
				{"doctype": "Policy Category", "category_name": "P-ESS Leave", "enabled": 1,
				 "action_label": "Apply for leave", "action_doctype": "Leave Application"}
			).insert(ignore_permissions=True)

	def policy(self, title, **values):
		doc = frappe.get_doc(
			{"doctype": "Company Policy", "policy_title": title, "category": "P-ESS Leave", "status": "Draft",
			 "effective_date": frappe.utils.today(), **values}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Company Policy", doc.name, {"status": "Published", "effective_date": frappe.utils.today()})
		return doc.name

	def test_policies_that_apply_to_me_with_content(self):
		mine = self.policy(
			"P-ESS Leave Policy", applies_to_all=1, summary="How leave works.", key_points="Point one\n\nPoint two",
			content_sections=[{"heading": "Leave types", "content": "<p>CL</p><script>x()</script>"}],
		)
		other_dept = frappe.db.get_value("Department", {"name": ("!=", self.emp.department), "is_group": 0}, "name")
		theirs = other_dept and self.policy("P-ESS Other Dept", applicable_departments=[{"department": other_dept}])

		frappe.set_user(self.emp.user_id)
		from alantech_erp.employee_self_service.api import get_my_policies

		result = get_my_policies()
		self.assertEqual(result["employee"], self.emp.name)
		by_name = {p["name"]: p for p in result["policies"]}
		self.assertIn(mine, by_name)
		if theirs:
			self.assertNotIn(theirs, by_name)  # HR included: the portal shows what applies to the user
		p = by_name[mine]
		self.assertEqual(p["key_points"], ["Point one", "Point two"])
		self.assertEqual(p["sections"][0]["heading"], "Leave types")
		self.assertNotIn("<script", p["sections"][0]["content"])
		self.assertEqual(p["action"], {"label": "Apply for leave", "doctype": "Leave Application"})
		self.assertEqual(p["badge"], "New")

	def test_no_employee_no_policies(self):
		from alantech_erp.employee_self_service.api import get_my_policies

		self.assertEqual(get_my_policies(), {"employee": None, "policies": []})  # Administrator

	def test_sidebar_opens_policy_page(self):
		row = next(i for i in frappe.get_doc("Sidebar", SHELL).items if i.label == "HR Policies")
		self.assertEqual((row.link_type, row.link_to), ("Page", "employee-policies"))
		self.assertTrue(frappe.db.exists("Page", "employee-policies"))


class TestPortalSelfAppraisal(IntegrationTestCase):
	"""ESS Appraisal row action "Submit Self Appraisal" (api.get_self_appraisal / submit_self_appraisal)."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")

	def appraisal(self, state):
		for name, employee in frappe.get_all(
			"Appraisal", filters={"workflow_state": state}, fields=["name", "employee"], as_list=True
		):
			user = frappe.db.get_value("Employee", employee, "user_id")
			if user:
				return name, user
		self.skipTest(f"needs an Appraisal in {state} whose employee has a user")

	def test_owner_submits_self_appraisal(self):
		from alantech_erp.employee_self_service import api

		name, user = self.appraisal("Self Appraisal")
		frappe.set_user(user)
		data = api.get_self_appraisal(name)
		ratings = {
			"alt_kpis": {r["row"]: 4 for r in data["kpis"]},
			"alt_competences": {r["row"]: 3 for r in data["competences"]},
			"self_ratings": {r["row"]: 0.8 for r in data["criteria"]},
		}
		self.assertEqual(api.submit_self_appraisal(name, ratings, "<p>My year</p>"), "Manager Review")

	def test_goal_approved_later_is_rated_and_draft_is_kept(self):
		from alantech_erp.employee_self_service import api

		name, user = self.appraisal("Self Appraisal")
		doc = frappe.get_doc("Appraisal", name)
		goal = frappe.new_doc("Goal")
		goal.update({
			"goal_name": "TEST late goal", "employee": doc.employee, "appraisal_cycle": doc.appraisal_cycle,
			"company": doc.company, "status": "Pending", "workflow_state": "Approved", "start_date": frappe.utils.nowdate(),
		})
		goal.name = "TEST-LATE-GOAL"
		goal.db_insert()
		frappe.set_user(user)
		data = api.get_self_appraisal(name)
		self.assertIn("TEST late goal", [r["label"] for r in data["kpis"]])
		ratings = {"alt_kpis": {goal.name: 3}}
		self.assertEqual(api.submit_self_appraisal(name, ratings, "half", draft=1), "Self Appraisal")
		data = api.get_self_appraisal(name)
		self.assertEqual({r["row"]: r["rating"] for r in data["kpis"]}[goal.name], 3)
		ratings = {
			"alt_kpis": {r["row"]: 4 for r in data["kpis"]},
			"alt_competences": {r["row"]: 3 for r in data["competences"]},
			"self_ratings": {r["row"]: 0.8 for r in data["criteria"]},
		}
		self.assertEqual(api.submit_self_appraisal(name, ratings), "Manager Review")

	def test_someone_else_cannot(self):
		from alantech_erp.employee_self_service import api

		name, user = self.appraisal("Self Appraisal")
		other = frappe.db.get_value("User", {"name": ("not in", [user, "Administrator", "Guest"]), "enabled": 1, "user_type": "System User"})
		frappe.set_user(other)
		with self.assertRaises(frappe.PermissionError):
			api.get_self_appraisal(name)

	def test_not_after_self_appraisal(self):
		from alantech_erp.employee_self_service import api

		name, user = self.appraisal("Finalised")
		frappe.set_user(user)
		with self.assertRaises(frappe.ValidationError):
			api.get_self_appraisal(name)

	def test_portal_appraisal_script_in_bundle(self):
		bundle = frappe.get_app_path("alantech_erp", "public", "js", "alantech_desk_bundle.js")
		with open(bundle) as f:
			text = f.read()
		self.assertIn("ess_appraisal.js", text)
		self.assertIn("alt_list_row_hooks", text)


class TestPortalDashboard(IntegrationTestCase):
	"""The portal's Home: page ess-dashboard (employee_self_service/dashboard.py)."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.emp = frappe.db.get_value(
			"Employee", {"status": "Active", "user_id": ("is", "set")}, ["name", "user_id"], as_dict=True
		)

	def tearDown(self):
		frappe.set_user("Administrator")

	def as_employee(self):
		if not self.emp:
			self.skipTest("needs an active Employee with a user")
		frappe.set_user(self.emp.user_id)

	def test_home_is_the_dashboard_page(self):
		home = frappe.get_doc("Sidebar", SHELL).items[0]
		self.assertEqual((home.label, home.link_type, home.link_to), ("Dashboard", "Page", "ess-dashboard"))
		page = frappe.get_doc("Page", "ess-dashboard")
		self.assertEqual(page.module, SHELL)
		self.assertFalse(page.roles)
		bundle = frappe.get_app_path("alantech_erp", "public", "js", "alantech_desk_bundle.js")
		with open(bundle) as f:
			self.assertIn('for (const page of ["ess-dashboard", "my-team"])', f.read())

	def test_no_employee_no_data(self):
		self.assertEqual(dashboard.get_dashboard(), {"employee": None})
		self.assertEqual(dashboard.get_month_view(), {"employee": None})

	def test_dashboard_is_about_my_employee(self):
		self.as_employee()
		data = dashboard.get_dashboard()
		self.assertEqual(data["employee"]["name"], self.emp.name)
		for key in ("attendance", "leave_balance", "documents_expiring", "pending_leaves", "announcements", "holidays"):
			self.assertIn(key, data)
		self.assertEqual(data["month_view"]["month"], today()[:7])
		self.assertEqual(data["leave_total"], flt(sum(r["balance"] for r in data["leave_balance"]), 1))

	def test_working_days_skip_holidays(self):
		self.as_employee()
		start = get_first_day(today())
		holidays = len(dashboard._holidays(self.emp.name, start, today()))
		a = dashboard.attendance_this_month(self.emp.name)
		self.assertEqual(a["working"], date_diff(today(), start) + 1 - holidays)
		self.assertTrue(0 <= a["pct"] <= 100 or not a["working"])

	def test_documents_expiring_only_mine_next_10_days(self):
		doc = frappe.db.get_value("Document", {"employee": ("is", "set")}, ["name", "employee"], as_dict=True)
		if not doc:
			self.skipTest("needs a Document with an employee")
		frappe.db.set_value("Document", doc.name, "expiry_date", add_days(today(), 5))
		mine = {r.name: r.days_left for r in dashboard.documents_expiring(doc.employee)}
		self.assertEqual(mine.get(doc.name), 5)
		other = frappe.db.get_value("Employee", {"name": ("!=", doc.employee), "status": "Active"})
		self.assertNotIn(doc.name, {r.name for r in dashboard.documents_expiring(other)})
		frappe.db.set_value("Document", doc.name, "expiry_date", add_days(today(), 30))
		self.assertNotIn(doc.name, {r.name for r in dashboard.documents_expiring(doc.employee)})

	def test_month_view(self):
		self.as_employee()
		view = dashboard.get_month_view("2026-02")
		self.assertEqual(view["month"], "2026-02")
		self.assertTrue(all(k.startswith("2026-02") for k in view["days"]))
		s = view["summary"]
		self.assertEqual(s["total"], s["present"] + s["absent"] + s["on_leave"] + s["half_day"])
		self.assertRaises(frappe.ValidationError, dashboard.get_month_view, "nonsense")

	def test_leave_type_abbreviation(self):
		self.assertEqual(dashboard._abbr("Casual Leave"), "CL")
		self.assertEqual(dashboard._abbr("Sick Leave"), "SL")
		self.assertEqual(dashboard._abbr("Leave Without Pay"), "LWP")
