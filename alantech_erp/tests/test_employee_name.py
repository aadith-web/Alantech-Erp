# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""First Name / Last Name: letters only (setup/employee_validation.py validate_employee_name)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.employee_validation import is_letters_only, validate_employee_name


class TestEmployeeName(IntegrationTestCase):
	def setUp(self):
		frappe.flags.alt_check_employee_name = True
		self.addCleanup(frappe.flags.pop, "alt_check_employee_name", None)

	def employee(self, first, last=None):
		doc = frappe.new_doc("Employee")
		doc.update({"first_name": first, "last_name": last})
		return doc

	def test_letters(self):
		for name in ("Arun", "Mohammed Ali", "José", "അനിൽ കുമാർ", "محمد", "अनिल"):
			self.assertTrue(is_letters_only(name), name)
		for name in ("Arun1", "Arun@", "K. P", "O'Neil", "Anne-Marie", "123", "Arun_K", "Arun\t"):
			self.assertFalse(is_letters_only(name), name)

	def test_new_employee(self):
		validate_employee_name(self.employee("Arun", "Kumar Das"))
		validate_employee_name(self.employee("Arun"))
		with self.assertRaises(frappe.ValidationError) as e:
			validate_employee_name(self.employee("Arun1", "Das#"))
		self.assertIn("First Name", str(e.exception))
		self.assertIn("Last Name", str(e.exception))

	def test_saved_employee_only_when_changed(self):
		name = "TEST-EMP-NAME"
		old = self.employee("Old 1")
		old.name = name
		old.db_insert()
		self.addCleanup(frappe.db.delete, "Employee", {"name": name})
		doc = frappe.get_doc("Employee", name)
		doc._doc_before_save = frappe.get_doc("Employee", name)
		validate_employee_name(doc)
		doc.first_name = "New 2"
		self.assertRaises(frappe.ValidationError, validate_employee_name, doc)

	def test_import_check(self):
		from alantech_erp.setup.employee_import_check import HOOK_FIELDS, validate_hooks

		path = "alantech_erp.setup.employee_validation.validate_employee_name"
		self.assertIn(path, validate_hooks())
		self.assertEqual(HOOK_FIELDS[path], ("first_name", "last_name"))
