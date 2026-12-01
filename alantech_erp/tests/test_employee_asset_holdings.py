# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Asset Holdings report: the scenarios QA verified on ClickUp 14yr2e56uzu (comment
1300450000092192), re-checked after the return-request changes (14yr2e58th7, 14yr2e58t39,
14yr2e58tav).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_asset_holdings

Integration, with two free single assets, a grouped asset with 2 free units and two active employees
of one company (skipped when there are none): Issue / Transfer / Return move the holder; draft and
cancelled movements are ignored; Sold / Scrapped are excluded; Company / Employee / Department /
Leaving only filters; one row per asset, no duplicates; employees without assets not shown; sorted
by employee then asset name; Issued On; grouped quantities; an approved return request (Good or
Damaged) removes the row at once.
Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty, unrepaired
from alantech_erp.alantech.report.employee_asset_holdings.employee_asset_holdings import execute

HANDOVER = "Employee Asset Handover"


class IntegrationTestEmployeeAssetHoldings(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		free = {"docstatus": 1, "custodian": ["is", "not set"], "location": ["is", "set"],
			"status": ["not in", ("Sold", "Scrapped", "Out of Order")]}
		singles = [a for a in frappe.get_all("Asset", filters={**free, "asset_quantity": ["<=", 1]},
			fields=["name", "asset_name", "company", "location", "asset_category"]) if not unrepaired([a.name])]
		company = singles[0].company if singles else None
		singles = [a for a in singles if a.company == company][:2]
		grouped = [g for g in frappe.get_all("Asset", filters={**free, "asset_quantity": [">", 1], "company": company},
			fields=["name", "asset_name", "company", "location"]) if available_qty(g.name) >= 2]
		employees = frappe.get_all("Employee", filters={"status": "Active", "company": company},
			fields=["name", "employee_name", "department"], order_by="creation", limit=2)
		if len(singles) < 2 or not grouped or len(employees) < 2:
			raise cls.skipTest(cls, "Need 2 free single assets, a grouped asset with 2 free units, 2 active employees")
		cls.company, cls.a1, cls.a2, cls.grouped = company, singles[0], singles[1], grouped[0]
		cls.e1, cls.e2 = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("holdings")
		self.addCleanup(frappe.db.rollback, save_point="holdings")
		self.minute = -30

	# --- helpers -----------------------------------------------------------------------
	def at(self):
		self.minute += 1
		return add_to_date(now_datetime(), minutes=self.minute)

	def handover(self, kind, employee, assets, submit=True):
		rows = []
		for asset, qty in assets:
			row = {"asset": asset.name, "qty": qty}
			if kind == "Receipt":
				row["return_location"] = asset.location
			rows.append(row)
		doc = frappe.get_doc({"doctype": HANDOVER, "transaction_type": kind, "transaction_date": self.at(),
			"employee": employee.name, "items": rows}).insert()
		if submit:
			doc.submit()
		return doc

	def report(self, **filters):
		return execute({"company": self.company, **filters})[1]

	def holders(self, asset, **filters):
		return [r["employee"] for r in self.report(**filters) if r["asset"] == asset.name]

	# --- scenarios -------------------------------------------------------------------------
	def test_issue_transfer_return_update_holder(self):
		self.assertEqual(self.holders(self.a1), [])
		self.handover("Issue", self.e1, [(self.a1, 1)])
		self.assertEqual(self.holders(self.a1), [self.e1.name])
		# transfer: received from e1, issued to e2
		self.handover("Receipt", self.e1, [(self.a1, 1)])
		self.handover("Issue", self.e2, [(self.a1, 1)])
		self.assertEqual(self.holders(self.a1), [self.e2.name])
		self.handover("Receipt", self.e2, [(self.a1, 1)])
		self.assertEqual(self.holders(self.a1), [])

	def test_erpnext_movement_transfer_between_employees(self):
		target = frappe.db.get_value("Location", {"name": ["!=", self.a1.location], "is_group": 0}, "name")
		if not target:
			self.skipTest("Need a second Location for an ERPNext Transfer")
		self.handover("Issue", self.e1, [(self.a1, 1)])
		movement = frappe.get_doc({"doctype": "Asset Movement", "company": self.company, "purpose": "Transfer",
			"transaction_date": self.at(), "assets": [{"asset": self.a1.name, "source_location": self.a1.location,
			"target_location": target, "from_employee": self.e1.name, "to_employee": self.e2.name}]})
		movement.insert()
		movement.submit()
		self.assertEqual(self.holders(self.a1), [self.e2.name])

	def test_draft_and_cancelled_movements_ignored(self):
		self.handover("Issue", self.e1, [(self.a1, 1)], submit=False)  # draft
		self.assertEqual(self.holders(self.a1), [])
		draft = frappe.get_doc({"doctype": "Asset Movement", "company": self.company, "purpose": "Issue",
			"transaction_date": self.at(), "assets": [{"asset": self.a2.name, "source_location": self.a2.location,
			"to_employee": self.e1.name}]}).insert()
		self.assertEqual(draft.docstatus, 0)
		self.assertEqual(self.holders(self.a2), [])
		issued = self.handover("Issue", self.e1, [(self.a2, 1), (self.grouped, 2)])
		issued.cancel()
		self.assertEqual(self.holders(self.a2), [])
		self.assertEqual(self.holders(self.grouped), [])

	def test_sold_and_scrapped_excluded(self):
		self.handover("Issue", self.e1, [(self.a1, 1), (self.a2, 1)])
		frappe.db.set_value("Asset", self.a1.name, "status", "Scrapped")
		frappe.db.set_value("Asset", self.a2.name, "status", "Sold")
		self.assertEqual(self.holders(self.a1), [])
		self.assertEqual(self.holders(self.a2), [])

	def test_filters(self):
		self.handover("Issue", self.e1, [(self.a1, 1)])
		self.handover("Issue", self.e2, [(self.a2, 1)])
		self.assertEqual({r["employee"] for r in self.report(employee=self.e1.name)}, {self.e1.name})
		if self.e1.department:
			self.assertTrue(all(r["department"] == self.e1.department for r in self.report(department=self.e1.department)))
			self.assertIn(self.e1.name, [r["employee"] for r in self.report(department=self.e1.department)])
		other = frappe.db.get_value("Company", {"name": ["!=", self.company]}, "name")
		if other:
			self.assertNotIn(self.a1.name, [r["asset"] for r in execute({"company": other})[1]])
		# Leaving only: Left, or a relieving / resignation date
		self.assertNotIn(self.e1.name, [r["employee"] for r in self.report(leaving_only=1)])
		frappe.db.set_value("Employee", self.e1.name, "relieving_date", add_to_date(now_datetime(), days=30, as_string=True)[:10])
		leaving = [r["employee"] for r in self.report(leaving_only=1)]
		self.assertIn(self.e1.name, leaving)
		self.assertNotIn(self.e2.name, leaving)

	def test_multiple_assets_separate_rows_no_duplicates(self):
		self.handover("Issue", self.e1, [(self.a1, 1), (self.a2, 1), (self.grouped, 2)])
		rows = [r for r in self.report(employee=self.e1.name)]
		keys = [(r["employee"], r["asset"]) for r in rows]
		self.assertEqual(len(keys), len(set(keys)))
		self.assertTrue({self.a1.name, self.a2.name, self.grouped.name} <= {r["asset"] for r in rows})
		self.assertEqual(next(r["qty"] for r in rows if r["asset"] == self.grouped.name), 2)

	def test_employee_without_assets_not_shown(self):
		self.handover("Issue", self.e1, [(self.a1, 1)])
		held_by_e2 = frappe.db.count("Asset", {"custodian": self.e2.name, "docstatus": 1})
		if not held_by_e2:
			self.assertNotIn(self.e2.name, [r["employee"] for r in self.report()])
		self.assertTrue(all(r["asset"] for r in self.report()))

	def test_sorted_by_employee_then_asset_name(self):
		self.handover("Issue", self.e1, [(self.a1, 1), (self.a2, 1)])
		self.handover("Issue", self.e2, [(self.grouped, 2)])
		rows = self.report()
		keys = [(r["employee_name"] or "", r["asset_name"] or "") for r in rows]
		self.assertEqual(keys, sorted(keys))

	def test_issued_on_is_latest_issue_to_holder(self):
		issue = self.handover("Issue", self.e1, [(self.a1, 1), (self.grouped, 2)])
		rows = {r["asset"]: r for r in self.report(employee=self.e1.name)}
		self.assertEqual(str(rows[self.a1.name]["issued_on"])[:16], str(issue.transaction_date)[:16])
		self.assertEqual(str(rows[self.grouped.name]["issued_on"])[:16], str(issue.transaction_date)[:16])

	# --- with the return requests (14yr2e58th7 / 14yr2e58t39 / 14yr2e58tav) -----------------
	def approve_return(self, employee, asset, condition, details=None):
		request = frappe.get_doc({"doctype": "Asset Request", "request_type": "Return", "employee": employee.name,
			"company": self.company, "asset": asset.name, "reason": "Done"}).insert()
		request.status, request.alt_condition, request.alt_damage_details = "Approved", condition, details
		request.save()
		request.submit()
		return request

	def test_approved_return_leaves_report(self):
		self.handover("Issue", self.e1, [(self.a1, 1), (self.a2, 1), (self.grouped, 2)])
		self.approve_return(self.e1, self.a1, "Good")
		self.approve_return(self.e1, self.a2, "Damaged", "Cracked")
		self.approve_return(self.e1, self.grouped, "Good")
		self.assertEqual(self.holders(self.a1) + self.holders(self.a2) + self.holders(self.grouped), [])
		self.assertEqual(frappe.db.get_value("Asset", self.a2.name, "status"), "Out of Order")
