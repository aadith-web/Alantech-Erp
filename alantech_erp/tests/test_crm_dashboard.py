# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""CRM Sales Dashboard data (alantech_erp/api/crm_dashboard.py; ClickUp 14yr2e597br).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_crm_dashboard

Records are written straight to the database (their CRM validations are tested elsewhere) and
rolled back after each test.
"""

import frappe
from frappe.utils import add_days, now_datetime, today

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.api.crm_dashboard import get_crm_dashboard

SOURCE = "TEST-CRM-DASH Source"


class TestCrmDashboard(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("UTM Source", SOURCE):
			frappe.get_doc({"doctype": "UTM Source", "name": SOURCE, "__newname": SOURCE}).db_insert()
		self.before = get_crm_dashboard(lead_source=SOURCE)

	def raw(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, **values})
		doc.name = values.get("name") or frappe.generate_hash(length=10)
		doc.db_insert()
		return doc

	def lead(self, **values):
		return self.raw("Lead", lead_name="TEST-CRM-DASH Lead", company_name="TEST Co", utm_source=SOURCE,
			lead_owner="Administrator", status="Open", **values)

	def deal(self, **values):
		values.setdefault("status", "Open")
		return self.raw("Opportunity", opportunity_from="Lead", title="TEST-CRM-DASH Deal", utm_source=SOURCE,
			opportunity_owner="Administrator", **values)

	def test_response_shape(self):
		d = self.before
		self.assertEqual(set(d["kpis"]), {"open_deals", "untouched_deals", "calls_today", "leads"})
		for table in ("tasks", "meetings", "todays_leads", "closing"):
			self.assertEqual(set(d[table]) - {"unavailable"}, {"total", "rows"}, table)
		self.assertIn("Sales Pipeline Analytics", d["routes"]["pipeline"])
		self.assertIn(SOURCE, [o["value"] for o in d["options"]["sources"]])

	def test_todays_lead_counts_and_lists(self):
		lead = self.lead()
		d = get_crm_dashboard(lead_source=SOURCE)
		self.assertEqual(d["kpis"]["leads"], self.before["kpis"]["leads"] + 1)
		self.assertEqual(d["todays_leads"]["total"], self.before["todays_leads"]["total"] + 1)
		row = next(r for r in d["todays_leads"]["rows"] if r["id"] == lead.name)
		self.assertEqual((row["name"], row["company"], row["source"]), ("TEST-CRM-DASH Lead", "TEST Co", SOURCE))

	def test_open_deal_untouched_until_an_activity(self):
		deal = self.deal(sales_stage="Prospecting", expected_closing=today(), base_opportunity_amount=1000)
		d = get_crm_dashboard(lead_source=SOURCE)
		self.assertEqual(d["kpis"]["open_deals"], self.before["kpis"]["open_deals"] + 1)
		self.assertEqual(d["kpis"]["untouched_deals"], self.before["kpis"]["untouched_deals"] + 1)
		self.assertIn({"name": "Prospecting", "count": 1}, d["pipeline"])
		self.assertIn(deal.name, [r["id"] for r in d["closing"]["rows"]])

		self.raw("Sales Activity", subject="TEST call", activity_type="Call", status="Completed",
			reference_doctype="Opportunity", reference_name=deal.name, activity_owner="Administrator",
			activity_date=now_datetime())
		d = get_crm_dashboard(lead_source=SOURCE)
		self.assertEqual(d["kpis"]["untouched_deals"], self.before["kpis"]["untouched_deals"])
		self.assertEqual(d["kpis"]["calls_today"], self.before["kpis"]["calls_today"] + 1)

	def test_closed_deal_is_not_open(self):
		self.deal(status="Lost", expected_closing=today())
		d = get_crm_dashboard(lead_source=SOURCE)
		self.assertEqual(d["kpis"]["open_deals"], self.before["kpis"]["open_deals"])

	def test_period_limits_closing_deals(self):
		self.deal(expected_closing=add_days(today(), 400))
		d = get_crm_dashboard(lead_source=SOURCE)
		self.assertEqual(d["closing"]["total"], self.before["closing"]["total"])

	def test_crm_task_lists_its_lead(self):
		lead = self.lead()
		self.raw("ToDo", status="Open", allocated_to="Administrator", description="<p>Call back TEST</p>",
			reference_type="Lead", reference_name=lead.name, priority="High", date=today())
		row = next(r for r in get_crm_dashboard(lead_owner="Administrator")["tasks"]["rows"] if r["related"] == f"Lead: {lead.name}")
		self.assertEqual((row["subject"], row["contact"]), ("Call back TEST", "TEST-CRM-DASH Lead"))
		self.assertEqual(row["related_route"], ["Form", "Lead", lead.name])

	def test_sales_user_sees_own_figures_by_default(self):
		user = frappe.get_all("Has Role", filters={"role": "Sales User", "parenttype": "User",
			"parent": ["not in", ["Administrator", "Guest"]]}, pluck="parent")
		user = next((u for u in user if not {"Sales Manager", "System Manager"} & set(frappe.get_roles(u))), None)
		if not user:
			self.skipTest("no Sales User without a manager role on this site")
		self.deal()  # owned by Administrator
		frappe.set_user(user)
		try:
			d = get_crm_dashboard(lead_source=SOURCE)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(d["kpis"]["open_deals"], 0)
