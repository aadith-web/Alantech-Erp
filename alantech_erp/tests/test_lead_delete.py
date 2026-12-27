# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Delete on a Lead: System Manager only (setup/role_needs.py ADMIN_DELETES)."""

import frappe
from frappe.tests import IntegrationTestCase


class TestLeadDelete(IntegrationTestCase):
	def test_system_manager_only(self):
		roles = {p.role for p in frappe.get_meta("Lead").permissions if p.delete and not p.permlevel}
		self.assertEqual(roles, {"System Manager"})

	def test_customer_is_never_deleted_with_it(self):
		from alantech_erp.sales.lead import delete_all_linked_docs

		doc = frappe.get_doc({"doctype": "Customer", "customer_name": "TEST-LD", "lead_name": "TEST-LD-LEAD"})
		doc.name = "TEST-LD"
		doc.db_insert()
		self.addCleanup(frappe.db.delete, "Customer", {"name": "TEST-LD"})
		with self.assertRaises(frappe.ValidationError) as e:
			delete_all_linked_docs(docs=[{"doctype": "Customer", "name": "TEST-LD"}], root_doctype="Lead", root_name="TEST-LD-LEAD")
		self.assertIn("TEST-LD", str(e.exception))
		self.assertTrue(frappe.db.exists("Customer", "TEST-LD"))
