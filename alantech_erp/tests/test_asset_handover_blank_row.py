# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Asset Handover: a new asset row has no Quantity / Condition until an asset is picked
(ClickUp 14yr2e58p0u).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_asset_handover_blank_row

Unit: Quantity and Condition have no default (Condition's first option is blank, since Frappe puts a
Select's first option into a new row), are read-only and not mandatory while the row has no asset.
Integration: a row added without an asset is blank; a row saved with only an asset (API / Data Import)
gets Quantity 1 and Condition Good; a grouped asset still needs a Quantity; the empty first row of a
new Issue is still dropped on save. Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import now_datetime

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty

DOCTYPE = "Employee Asset Handover"
ITEM = "Employee Asset Handover Item"


class UnitTestBlankRow(UnitTestCase):
	def test_no_defaults_and_locked_until_asset(self):
		meta = frappe.get_meta(ITEM)
		for fieldname in ("qty", "condition"):
			df = meta.get_field(fieldname)
			self.assertFalse(df.default, fieldname)
			self.assertEqual(df.read_only_depends_on, "eval:!doc.asset", fieldname)
			# not marked mandatory on an empty row (red border), mandatory once the row has an asset
			self.assertFalse(df.reqd, fieldname)
			self.assertEqual(df.mandatory_depends_on, "eval:doc.asset", fieldname)
		# a Select gets its first option on a new row: that must be the blank one
		self.assertEqual(meta.get_field("condition").options.split("\n")[0], "")


class IntegrationTestBlankRow(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		free = {"docstatus": 1, "custodian": ["is", "not set"], "status": ["not in", ("Sold", "Scrapped", "Out of Order")]}
		fields = ["name", "company"]
		cls.single = (frappe.get_all("Asset", filters={**free, "asset_quantity": ["<=", 1]}, fields=fields, limit=1) or [None])[0]
		cls.grouped = (frappe.get_all("Asset", filters={**free, "asset_quantity": [">", 1]}, fields=fields, limit=1) or [None])[0]
		company = (cls.single or cls.grouped or {}).get("company")
		employee = company and frappe.get_all("Employee", filters={"status": "Active", "company": company}, pluck="name",
			order_by="creation", limit=1)
		cls.employee = employee[0] if employee else None

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("handover_blank")
		self.addCleanup(frappe.db.rollback, save_point="handover_blank")

	def new_issue(self, *rows):
		return frappe.get_doc({"doctype": DOCTYPE, "transaction_type": "Issue", "transaction_date": now_datetime(),
			"employee": self.employee, "items": list(rows)})

	def test_added_row_is_blank(self):
		doc = frappe.new_doc(DOCTYPE)
		row = doc.append("items", {})
		self.assertFalse(row.qty)
		self.assertFalse(row.condition)

	def test_damaged_kept_and_details_required(self):
		if not (self.single and self.employee):
			self.skipTest("Need a free single asset and an employee")
		with self.assertRaises(frappe.ValidationError):
			self.new_issue({"asset": self.single.name, "condition": "Damaged"}).insert()
		doc = self.new_issue({"asset": self.single.name, "condition": "Damaged", "issue_description": "Dent"}).insert()
		self.assertEqual(doc.items[0].condition, "Damaged")

	def test_asset_only_row_gets_qty_1_and_good(self):
		if not (self.single and self.employee):
			self.skipTest("Need a free single asset and an employee")
		doc = self.new_issue({"asset": self.single.name}).insert()
		self.assertEqual((doc.items[0].qty, doc.items[0].condition), (1, "Good"))

	def test_grouped_asset_needs_quantity(self):
		if not (self.grouped and self.employee) or self.grouped.company != frappe.db.get_value("Employee", self.employee, "company"):
			self.skipTest("Need a free grouped asset and an employee of its company")
		if available_qty(self.grouped.name) < 1:
			self.skipTest("Grouped asset fully issued")
		with self.assertRaises(frappe.ValidationError) as raised:
			self.new_issue({"asset": self.grouped.name}).insert()
		self.assertIn("Quantity", str(raised.exception))

	def test_empty_row_still_dropped(self):
		if not (self.single and self.employee):
			self.skipTest("Need a free single asset and an employee")
		doc = self.new_issue({"asset": self.single.name}, {}).insert()
		self.assertEqual(len(doc.items), 1)
		self.assertEqual(doc.total_assets, 1)
