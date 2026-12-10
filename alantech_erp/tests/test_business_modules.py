# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""HR & Payroll and Sales & CRM sidebars and their section dashboards (ClickUp 14yr2e597br;
alantech_erp/setup/business_modules.py, hr_and_payroll/sidebar, sales_and_crm/sidebar).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_business_modules
"""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase, UnitTestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from alantech_erp.setup import business_modules as bm

SIDEBARS = {"HR & Payroll": "HR and Payroll", "Sales & CRM": "Sales and CRM"}
# Sections that are lists of masters / settings / reports, with no dashboard of their own
NO_DASHBOARD = {"Dashboards", "Master Data", "Settings", "Reports", "Setup & Settings"}
LINK_DOCTYPE = {"DocType": "DocType", "Report": "Report", "Dashboard": "Dashboard", "Page": "Page", "Workspace": "Workspace"}


def sections(sidebar):
	"""[(section label, [rows])] in sidebar order; rows before the first section go under ''."""
	out = [("", [])]
	for item in frappe.get_doc("Sidebar", sidebar).items:
		if item.type == "Section Break":
			out.append((item.label, []))
		else:
			out[-1][1].append(item)
	return out


class TestSpecHelpers(UnitTestCase):
	def test_trend_counts_or_sums_by_month(self):
		count = bm.trend("C", "Lead", "creation")
		self.assertEqual((count["chart_type"], count["based_on"], count["time_interval"]), ("Count", "creation", "Monthly"))
		total = bm.trend("S", "Quotation", "transaction_date", value_field="base_grand_total")
		self.assertEqual((total["chart_type"], total["value_based_on"]), ("Sum", "base_grand_total"))

	def test_split_groups_by_field(self):
		count = bm.split("G", "Lead", "status")
		self.assertEqual((count["chart_type"], count["group_by_based_on"], count["group_by_type"]), ("Group By", "status", "Count"))
		total = bm.split("G", "Opportunity", "sales_stage", value_field="base_opportunity_amount")
		self.assertEqual((total["group_by_type"], total["aggregate_function_based_on"]), ("Sum", "base_opportunity_amount"))

	def test_filters_carry_the_doctype(self):
		self.assertEqual(
			json.loads(bm._filters_json("Lead", [["status", "=", "Open"], bm.this("creation")])),
			[["Lead", "status", "=", "Open"], ["Lead", "creation", "Timespan", "this month"]],
		)


class TestBusinessModuleSidebars(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		bm.execute()

	def test_sidebars_are_shipped_in_their_own_modules(self):
		for sidebar, module in SIDEBARS.items():
			doc = frappe.get_doc("Sidebar", sidebar)
			self.assertEqual((doc.module, doc.app, doc.standard), (module, "alantech_erp", 1))

	def test_home_opens_first(self):
		hr = frappe.get_doc("Sidebar", "HR & Payroll").items[0]
		self.assertEqual((hr.label, hr.link_type, hr.link_to), ("Home", "Workspace", "HR & Payroll"))
		self.assertEqual(frappe.db.get_value("Workspace", "HR & Payroll", "module"), "HR and Payroll")
		crm = frappe.get_doc("Sidebar", "Sales & CRM").items[0]
		self.assertEqual((crm.label, crm.link_type, crm.link_to), ("Home", "Dashboard", "CRM"))

	def test_every_link_exists(self):
		for sidebar in SIDEBARS:
			for item in frappe.get_doc("Sidebar", sidebar).items:
				if item.type == "Link":
					self.assertTrue(
						frappe.db.exists(LINK_DOCTYPE[item.link_type], item.link_to),
						f"{sidebar}: {item.link_type} {item.link_to} does not exist",
					)

	def test_no_destination_listed_twice(self):
		# a sidebar keeps the first row per destination and silently drops the rest
		for sidebar in SIDEBARS:
			keys = [(i.link_type, i.link_to) for i in frappe.get_doc("Sidebar", sidebar).items if i.type == "Link"]
			self.assertEqual(len(keys), len(set(keys)), sidebar)

	def test_each_section_opens_its_dashboard_first(self):
		for sidebar in SIDEBARS:
			for label, rows in sections(sidebar)[1:]:
				if label in NO_DASHBOARD:
					continue
				self.assertTrue(rows, f"{sidebar} > {label} is empty")
				self.assertEqual((rows[0].label, rows[0].link_type), ("Dashboard", "Dashboard"), f"{sidebar} > {label}")

	def test_all_reports_under_reports(self):
		for sidebar in SIDEBARS:
			for label, rows in sections(sidebar):
				for row in rows:
					if row.link_type == "Report":
						self.assertEqual(label, "Reports", f"{sidebar}: report {row.link_to} is under {label!r}")
			reports = dict(sections(sidebar))["Reports"]
			self.assertTrue(reports and all(r.link_type == "Report" for r in reports), sidebar)

	def test_workbook_sections_in_order(self):
		hr = [label for label, _rows in sections("HR & Payroll")[1:]]
		self.assertEqual(hr[:3], ["Dashboards", "Employee", "Attendance & Shifts"])
		self.assertEqual(hr[-2:], ["Master Data", "Settings"])
		crm = [label for label, _rows in sections("Sales & CRM")[1:]]
		self.assertEqual(crm[:3], ["Dashboards", "Lead Enquiry", "Leads & Customers"])
		self.assertEqual(crm[-1], "Settings")

	def test_shells_in_boot(self):
		from frappe.boot import get_module_sidebars

		frappe.set_user("Administrator")
		try:
			boot = get_module_sidebars()
		finally:
			frappe.set_user("Administrator")
		for sidebar in SIDEBARS:
			self.assertIn(sidebar, boot)
		# a workspace opens in its module's sidebar: the HR home is HR & Payroll's own
		self.assertEqual(boot["HR & Payroll"]["workspaces"], ["HR & Payroll"])


class TestSectionDashboards(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		bm.execute()

	def test_dashboards_have_their_cards_and_charts(self):
		for name, (module, cards, charts) in bm.DASHBOARDS.items():
			doc = frappe.get_doc("Dashboard", name)
			self.assertEqual(doc.module, module)
			self.assertEqual([r.card for r in doc.cards], [c["label"] for c in cards], name)
			self.assertEqual([r.chart for r in doc.charts], [c["chart_name"] for c in charts], name)

	def test_cards_and_charts_compute(self):
		from frappe.desk.doctype.dashboard_chart.dashboard_chart import get as chart_data
		from frappe.desk.doctype.number_card.number_card import get_result

		for name in bm.DASHBOARDS:
			for row in frappe.get_doc("Dashboard", name).cards:
				card = frappe.get_doc("Number Card", row.card)
				self.assertIsNotNone(get_result(card, card.filters_json), row.card)
			for row in frappe.get_doc("Dashboard", name).charts:
				chart_data(chart_name=row.chart, refresh=1)  # raises on a bad field or filter

	def test_rerun_keeps_admin_changes(self):
		doc = frappe.get_doc("Dashboard", "Leave")
		doc.charts = doc.charts[:1]
		doc.save(ignore_permissions=True)
		bm.execute()
		self.assertEqual(len(frappe.get_doc("Dashboard", "Leave").charts), 1)

	def test_empty_dashboard_is_filled(self):
		doc = frappe.get_doc("Dashboard", "Campaigns")
		doc.cards, doc.charts = [], []
		doc.save(ignore_permissions=True)
		bm.execute()
		self.assertEqual(len(frappe.get_doc("Dashboard", "Campaigns").cards), len(bm.DASHBOARDS["Campaigns"][1]))

	def test_home_cards_point_at_new_sidebars(self):
		if not frappe.db.exists("DocType", "Alantech Home Link"):
			self.skipTest("alantech_branding not installed")
		home = frappe.get_single("Alantech Home Settings")
		home.append("modules", {"label": "CRM", "link_type": "Workspace", "target": "crm", "enabled": 1})
		home.append("modules", {"label": "HR & Payroll", "link_type": "Workspace", "target": "hr", "enabled": 1})
		home.flags.ignore_validate = True
		home.save(ignore_permissions=True)
		bm.point_home_cards()
		rows = {r[0]: (r[1], r[2]) for r in frappe.db.sql(
			"select label, link_type, target from `tabAlantech Home Link` where parentfield='modules'")}
		self.assertEqual(rows["CRM"], ("URL", "/desk/sales-and-crm/dashboard-view/CRM"))
		self.assertEqual(rows["HR & Payroll"], ("Workspace", "HR & Payroll"))
