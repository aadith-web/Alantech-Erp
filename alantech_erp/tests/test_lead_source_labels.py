# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""One name "Lead Source" and one list behind it (setup/lead_source_labels.py)."""

import frappe
from frappe import _
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import lead_source_labels as labels


class TestLeadSourceLabels(IntegrationTestCase):
	def test_labels(self):
		labels.execute()
		frappe.translate.clear_cache()
		self.assertEqual(_("UTM Source", lang="en"), "Lead Source")
		fields = labels.source_fields()
		self.assertIn(("Lead", "utm_source"), fields)
		for doctype, fieldname in fields:
			self.assertEqual(frappe.get_meta(doctype).get_label(fieldname), "Lead Source", doctype)

	def test_names_of_the_unused_list_are_copied(self):
		from alantech_erp.patches.v16.one_lead_source_list import execute

		name = "TEST-LS Forum"
		self.addCleanup(frappe.db.delete, "Lead Source", {"name": name})
		self.addCleanup(frappe.db.delete, "UTM Source", {"name": name})
		frappe.get_doc({"doctype": "Lead Source", "source_name": name}).insert(ignore_permissions=True)
		execute()
		execute()  # again: nothing new
		self.assertTrue(frappe.db.exists("UTM Source", name))

	def test_zoho_import_fills_the_form_field(self):
		from alantech_erp.sales.zoho_import import map_lead

		self.addCleanup(frappe.db.delete, "UTM Source", {"name": "TEST-LS Zoho"})
		self.assertEqual(map_lead({"First Name": "A", "Lead Source": "TEST-LS Zoho"}).utm_source, "TEST-LS Zoho")
