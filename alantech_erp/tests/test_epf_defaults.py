# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""EPF toggles ticked by default on a new Salary Structure Assignment (setup/india_payroll.py).

ClickUp: https://app.clickup.com/t/14yr2e596by

Covered:
- Property Setters: default 1 for EPF Applicable and Contribute on Actual PF Wage.
- A new assignment (frappe.new_doc, as the form; insert without the fields, as the Create Salary
  Structure popup) has both ticked; values sent as 0 stay 0.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_epf_defaults

Data: each test runs in a savepoint that is rolled back.
"""

import unittest

import frappe
from frappe.utils import add_months, get_first_day, getdate

from alantech_erp.setup.india_payroll import ASSIGNMENT, EPF_DEFAULT_ON, set_epf_defaults
from alantech_erp.setup.salary_structure_popup import create_salary_structure_assignment

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

COMPANY = "Alantech Industries India Pvt Ltd"
GRADE = "L3-B3"


@unittest.skipUnless(
	all(frappe.get_meta(ASSIGNMENT).has_field(f) for f in EPF_DEFAULT_ON), "India Payroll not installed"
)
class TestEpfDefaults(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("epfdef")
		self.addCleanup(frappe.db.rollback, save_point="epfdef")
		set_epf_defaults()
		frappe.clear_cache(doctype=ASSIGNMENT)

	def test_property_setters(self):
		for fieldname in EPF_DEFAULT_ON:
			self.assertEqual(frappe.get_meta(ASSIGNMENT).get_field(fieldname).default, "1")

	def test_new_doc_ticked(self):
		doc = frappe.new_doc(ASSIGNMENT)
		self.assertEqual([doc.get(f) for f in EPF_DEFAULT_ON], [1, 1])

	def test_popup_assignment_ticked(self):
		emp = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": "TEST-EPFDEF Popup",
				"company": COMPANY,
				"gender": "Female",
				"date_of_birth": "1992-03-10",
				"date_of_joining": add_months(getdate(), -24),
				"status": "Active",
				"grade": GRADE,
			}
		).insert(ignore_permissions=True)
		result = create_salary_structure_assignment(
			emp.name, GRADE, "C", get_first_day(add_months(getdate(), -1)), submit=0
		)
		values = frappe.db.get_value(ASSIGNMENT, result["name"], list(EPF_DEFAULT_ON), as_dict=True)
		self.assertEqual([values[f] for f in EPF_DEFAULT_ON], [1, 1])

	def test_untick_kept(self):
		doc = frappe.new_doc(ASSIGNMENT)
		doc.update({f: 0 for f in EPF_DEFAULT_ON})
		self.assertEqual([doc.get(f) for f in EPF_DEFAULT_ON], [0, 0])
