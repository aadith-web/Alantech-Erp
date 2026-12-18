"""Sales & CRM sidebar: a single Dashboard link (alantech_erp/setup/sales_crm_dashboard.py).

Pure checks on the sidebar items: no site needed.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_sales_crm_dashboard
"""

import unittest

from alantech_erp.setup import sales_crm_dashboard as scd


def link(label, link_type, link_to):
	return {"type": "Link", "label": label, "link_type": link_type, "link_to": link_to, "indent": 0}


def section(label):
	return {"type": "Section Break", "label": label, "link_type": "DocType", "indent": 1}


ITEMS = [
	link("Home", "Dashboard", "CRM"),
	section("Dashboards"),
	link("CRM", "Dashboard", "CRM"),
	link("Selling", "Dashboard", "Selling"),
	section("Lead Enquiry"),
	link("Dashboard", "Dashboard", "Lead Enquiry"),
	link("Lead", "DocType", "Lead"),
	section("Campaigns"),
	link("Dashboard", "Dashboard", "Campaigns"),
	link("Campaign", "DocType", "Campaign"),
	section("Reports"),
	link("Quotation Trends", "Report", "Quotation Trends"),
]


class TestSalesCrmDashboard(unittest.TestCase):
	def dashboard_links(self, items):
		return [i["link_to"] for i in items if i.get("link_type") == "Dashboard"]

	def test_one_dashboard_link_only(self):
		out = scd.single_dashboard_items(ITEMS, "Sales Manager Dashboard")
		self.assertEqual(self.dashboard_links(out), ["Sales Manager Dashboard"])
		self.assertEqual(out[0]["label"], "Dashboard")
		self.assertEqual(out[0]["item_type"], "Dashboard")

	def test_doctype_and_report_links_kept(self):
		out = scd.single_dashboard_items(ITEMS, "Sales Manager Dashboard")
		self.assertEqual(
			[i["link_to"] for i in out if i.get("type") == "Link" and i.get("link_type") != "Dashboard"],
			["Lead", "Campaign", "Quotation Trends"],
		)

	def test_sections_without_links_dropped(self):
		out = scd.single_dashboard_items(ITEMS, "Sales Manager Dashboard")
		labels = [i["label"] for i in out if i.get("type") == "Section Break"]
		self.assertEqual(labels, ["Lead Enquiry", "Campaigns", "Reports"])

	def test_no_flag_means_no_dashboard_link(self):
		out = scd.single_dashboard_items(ITEMS, None)
		self.assertEqual(self.dashboard_links(out), [])
		self.assertEqual([i["link_to"] for i in out if i.get("type") == "Link"], ["Lead", "Campaign", "Quotation Trends"])

	def test_input_not_mutated(self):
		before = [dict(i) for i in ITEMS]
		scd.single_dashboard_items(ITEMS, "CRM")
		self.assertEqual(ITEMS, before)


if __name__ == "__main__":
	unittest.main()
