# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Asset list shows the Item Code column (ClickUp 14yr2e58nuj)."""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from alantech_erp.setup import asset_list_view


class TestAssetListViewUnit(UnitTestCase):
	def test_item_code_is_a_list_field(self):
		self.assertIn("item_code", asset_list_view.LIST_FIELDS)


class TestAssetListView(IntegrationTestCase):
	def test_item_code_in_list_view(self):
		asset_list_view.execute()
		df = frappe.get_meta("Asset").get_field("item_code")
		self.assertEqual(df.in_list_view, 1)
		self.assertEqual(df.in_standard_filter, 1)  # the filter stays

	def test_execute_is_idempotent(self):
		asset_list_view.execute()
		asset_list_view.execute()
		self.assertEqual(frappe.db.count("Property Setter",
			{"doc_type": "Asset", "field_name": "item_code", "property": "in_list_view"}), 1)

	def test_list_returns_item_code(self):
		rows = frappe.get_list("Asset", fields=["name", "item_code"], limit=1)
		for row in rows:
			self.assertTrue(row.item_code)
