# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Accounts and assets (setup/role_needs.py ASSET_RIGHTS): who makes and submits an Asset. Rights only."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.role_needs import ASSET_REPORTS


def rights(doctype, role):
	rows = [p for p in frappe.get_meta(doctype).permissions if p.role == role and not p.permlevel]
	return {r for r in ("read", "write", "create", "submit", "cancel") if any(p.get(r) for p in rows)}


class TestAssetAccountsRoles(IntegrationTestCase):
	def test_heads(self):
		for role in ("Accounts Head", "Finance Manager"):
			for doctype in ("Asset", "Asset Repair", "Asset Depreciation Schedule"):
				self.assertEqual(rights(doctype, role), {"read", "write", "create", "submit", "cancel"}, (role, doctype))

	def test_executive_prepares_a_draft(self):
		self.assertEqual(rights("Asset", "Accounts Executive"), {"read", "write", "create"})

	def test_hr_only_reads(self):
		for role in ("HR Manager", "HR User"):
			self.assertEqual(rights("Asset", role), {"read"}, role)

	def test_reports(self):
		for report in ASSET_REPORTS:
			roles = {r.role for r in frappe.get_doc("Report", report).roles}
			self.assertLessEqual({"Accounts Head", "Finance Manager"}, roles, report)
