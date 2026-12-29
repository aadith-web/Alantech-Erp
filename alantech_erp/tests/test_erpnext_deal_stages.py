# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""ERPNext's own Sales Stages merged into Zoho's (patches/v16/erpnext_deal_stages_to_zoho.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.patches.v16.erpnext_deal_stages_to_zoho import MERGED, execute


class TestErpnextDealStages(IntegrationTestCase):
	def test_deals_and_settings_move(self):
		frappe.db.savepoint("deal_stages")
		self.addCleanup(frappe.db.rollback, save_point="deal_stages")
		for stage in ("Prospecting", "Identifying Decision Makers", "TEST-Own Stage"):
			if not frappe.db.exists("Sales Stage", stage):
				frappe.get_doc({"doctype": "Sales Stage", "stage_name": stage}).insert()
			doc = frappe.get_doc({"doctype": "Opportunity", "sales_stage": stage, "alt_deal_stage": stage, "status": "Open"})
			doc.name = f"TEST-EDS {stage}"
			doc.db_insert()
		crm = frappe.get_single("CRM Settings")
		field = next(f.fieldname for f in crm.meta.get_table_fields() if f.options == "Deal Stage Setting")
		before = [r.sales_stage for r in crm.get(field)]
		crm.append(field, {"sales_stage": "Prospecting", "probability": 10, "forecast_category": "Pipeline", "deal_status": "Open"})
		crm.flags.ignore_mandatory = True
		crm.save()
		execute()
		execute()
		stage = lambda name: frappe.db.get_value("Opportunity", f"TEST-EDS {name}", ["sales_stage", "alt_deal_stage"])
		self.assertEqual(stage("Prospecting"), ("Qualification", "Qualification"))
		self.assertEqual(stage("Identifying Decision Makers"), ("Identify Decision Makers", "Identify Decision Makers"))
		self.assertEqual(stage("TEST-Own Stage"), ("TEST-Own Stage", "TEST-Own Stage"))
		self.assertFalse(frappe.get_all("Sales Stage", {"name": ["in", list(MERGED)]}))
		self.assertEqual([r.sales_stage for r in frappe.get_single("CRM Settings").get(field)], [s for s in before if s not in MERGED])
