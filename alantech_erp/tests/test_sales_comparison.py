# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Compare filter of the Sales & CRM dashboard (alantech_erp/api/sales_comparison.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_sales_comparison

Uses the TEST-P13 records of test_sales_dashboard.
"""

import json
from unittest.mock import patch

import frappe

from alantech_erp.api import sales_comparison as sc
from alantech_erp.api import sales_dashboard as sd
from alantech_erp.tests import test_sales_dashboard as base


class TestSalesComparison(base.IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.seed()

	@classmethod
	def tearDownClass(cls):
		base.cleanup()
		frappe.db.delete("Branch", {"name": ["like", f"{base.P}%"]})
		frappe.db.commit()
		super().tearDownClass()

	def tearDown(self):
		self.as_user("Administrator")

	def as_user(self, user):
		frappe.set_user(user)
		frappe.local.alt_visible_users = {}
		frappe.local.alt_sales_person_of_user = {}

	def compare(self, user, compare_by, items, **filters):
		self.as_user(user)
		data = sc.get_sales_comparison(compare_by, json.dumps(items), **filters)
		return data, {r["label"]: r for r in data["rows"]}

	def values(self, row):
		return [v["value"] for v in row["values"]]

	def test_territories_match_the_dashboard(self):
		territories = [base.TERRITORY, "All Territories"]
		data, rows = self.compare(base.MANAGER, "territory", territories)
		for i, territory in enumerate(territories):
			kpis = sd.get_sales_dashboard(territory=territory)["kpis"]
			self.assertEqual(self.values(rows["Open Deals (today)"])[i], kpis["open_opportunities"]["count"])
			self.assertEqual(self.values(rows["Pipeline Value (today)"])[i], kpis["open_opportunities"]["value"])
			self.assertEqual(self.values(rows["Booked Revenue"])[i], kpis["booked"]["value"])
		self.assertEqual(rows["Booked Revenue"]["difference"], 500000)
		self.assertEqual(rows["Booked Revenue"]["best"], [0])
		self.assertNotIn("Sales Target", rows)  # targets are by person, not territory
		self.assertEqual([c["label"] for c in data["columns"]], territories)

	def test_lower_is_better_for_lost(self):
		_data, rows = self.compare(base.MANAGER, "territory", [base.TERRITORY, "All Territories"])
		self.assertEqual(rows["Lost Deals"]["best"], [1])

	def test_salespersons_have_targets(self):
		_data, rows = self.compare(base.MANAGER, "sales_person", [base.SP_MANAGER, base.SP_EXEC])
		self.assertAlmostEqual(self.values(rows["Sales Target"])[1], base.TARGET, delta=1)
		self.assertEqual(self.values(rows["Booked Revenue"]), [500000, 500000])

	def test_branches(self):
		branches = []
		self.as_user("Administrator")
		for name in ("TEST-P13 Branch A", "TEST-P13 Branch B"):
			if not frappe.db.exists("Branch", name):
				frappe.get_doc({"doctype": "Branch", "branch": name}).insert(ignore_permissions=True)
			branches.append(name)
		frappe.db.set_value("Employee", {"name": ["like", f"{base.P}-EMP-%"]}, "branch", branches[0])
		_data, rows = self.compare(base.MANAGER, "branch", branches)
		self.assertEqual(self.values(rows["Booked Revenue"]), [500000, 0])
		self.assertEqual(self.values(rows["Sales Target"])[1], 0)  # nobody in the branch: no target

	def test_periods(self):
		_data, rows = self.compare(base.MANAGER, "period", ["this_fy", "last_fy"])
		self.assertEqual(self.values(rows["Booked Revenue"]), [500000, 0])
		self.assertNotIn("Open Deals (today)", rows)

	def test_executive_sees_and_compares_own_records_only(self):
		data, rows = self.compare(base.EXEC, "territory", [base.TERRITORY, "All Territories"], sales_person=base.SP_MANAGER)
		self.assertTrue(data["own_records"])
		self.assertEqual(self.values(rows["Open Deals (today)"]), [4, 0])
		self.as_user(base.EXEC)
		offered = {d["value"] for d in sc.get_comparison_options()["dimensions"]}
		self.assertFalse(offered & {"branch", "sales_person"})
		with self.assertRaises(frappe.PermissionError):
			self.compare(base.EXEC, "sales_person", [base.SP_MANAGER, base.SP_EXEC])

	def test_manager_stays_in_own_team(self):
		with self.assertRaises(frappe.PermissionError):
			self.compare(base.MANAGER, "sales_person", [base.SP_EXEC, "Sales Team"])

	def test_margin_only_with_permission(self):
		pair = [base.TERRITORY, "All Territories"]
		self.assertIn("Estimated Gross Profit", self.compare(base.MANAGER, "territory", pair)[1])
		with patch.object(sd, "can_see_margin", return_value=False):
			rows = self.compare(base.MANAGER, "territory", pair)[1]
		self.assertNotIn("Estimated Gross Profit", rows)
		self.assertNotIn("Estimated Margin", rows)

	def test_items_are_checked(self):
		for items in ([base.TERRITORY], [base.TERRITORY, base.TERRITORY], ["a", "b", "c", "d", "e"]):
			self.assertRaises(frappe.ValidationError, self.compare, base.MANAGER, "territory", items)
		self.assertRaises(frappe.PermissionError, self.compare, base.MANAGER, "territory", [base.TERRITORY, "No Such Place"])
		self.assertRaises(frappe.PermissionError, self.compare, base.MANAGER, "owner", ["a", "b"])

	def test_excel(self):
		self.as_user(base.MANAGER)
		sc.export_sales_comparison("territory", json.dumps([base.TERRITORY, "All Territories"]))
		self.assertTrue(frappe.response["filecontent"].startswith(b"PK"))
