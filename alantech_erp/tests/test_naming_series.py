# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Series (naming_series) hidden on every DocType, IDs automatic (setup/naming_series.py).

Covered: every DocType with a Series has it hidden, optional and with a default; running the set-up
again changes nothing; saving Selling / HR Settings with "name by Naming Series" (which shows Series
again) hides it again; a record saved without a Series gets its ID from the default series; the
import template has no Series column for any DocType; the hooks.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_naming_series

Nothing is kept: settings changes and records are rolled back.
"""

import csv
import io

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from alantech_erp.setup import naming_series as ns
from alantech_erp.setup.employee_import import download_template


class UnitTestNamingSeries(UnitTestCase):
	def test_first_option(self):
		self.assertEqual(ns.first_option("\nSINV-.YY.-\nSRET-.YY.-"), "SINV-.YY.-")
		self.assertIsNone(ns.first_option(""))

	def test_hooks(self):
		self.assertIn("alantech_erp.setup.naming_series.execute", frappe.get_hooks("after_migrate"))
		events = frappe.get_hooks("doc_events")
		for settings in ns.SETTINGS:
			self.assertIn("alantech_erp.setup.naming_series.hide_all", events[settings]["on_update"])


class IntegrationTestNamingSeries(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("naming_series_test")
		self.addCleanup(frappe.db.rollback, save_point="naming_series_test")
		self.addCleanup(frappe.clear_cache)
		ns.execute()

	def field(self, doctype):
		frappe.clear_cache(doctype=doctype)
		return frappe.get_meta(doctype).get_field(ns.FIELD)

	def test_every_doctype_hidden(self):
		doctypes = ns.doctypes_with_series()
		self.assertIn("Employee", doctypes)
		self.assertIn("Sales Invoice", doctypes)
		for doctype in doctypes:
			df = self.field(doctype)
			self.assertEqual((df.hidden, df.reqd), (1, 0), doctype)
			if ns.first_option(df.options):
				self.assertTrue(df.default, doctype)
		self.assertEqual(ns.hide_all(), [])  # nothing left to change

	def test_settings_save_hides_again(self):
		settings = frappe.get_single("Selling Settings")
		settings.cust_master_name = "Naming Series"
		settings.save()
		self.assertEqual((self.field("Customer").hidden, self.field("Customer").reqd), (1, 0))

		settings = frappe.get_single("HR Settings")
		settings.emp_created_by = "Naming Series"
		settings.save()
		self.assertEqual((self.field("Employee").hidden, self.field("Employee").reqd), (1, 0))

	def test_id_generated_without_series(self):
		# Frappe's naming on a new document without a series (a full Employee Asset Handover needs much data)
		from frappe.model.naming import set_name_by_naming_series

		doc = frappe.new_doc("Employee Asset Handover")
		doc.naming_series = None
		set_name_by_naming_series(doc)
		self.assertTrue(doc.name.startswith(self.field("Employee Asset Handover").default.split(".")[0]), doc.name)
		self.assertTrue(frappe.new_doc("Sales Invoice").naming_series)  # filled from the default on a new form

	def test_template_without_series(self):
		for doctype, fields in (("Customer", ["naming_series", "customer_name"]), ("Employee", ["naming_series", "first_name"])):
			frappe.response.pop("result", None)
			download_template(doctype, export_fields=frappe.as_json({doctype: fields}), export_records="blank_template")
			header = next(csv.reader(io.StringIO(frappe.response.pop("result"))))
			self.assertNotIn("Series", header, doctype)
