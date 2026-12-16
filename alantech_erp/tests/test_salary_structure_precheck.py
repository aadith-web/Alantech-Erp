# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Create Salary Structure: payroll fields checked before the popup, Gross Amount editable.

ClickUp: https://app.clickup.com/t/14yr2e5964a

Covered:
- missing_payroll_fieldnames: field names + labels for the button's check, Payroll Bank Details
  first (IFSC as the field the form has), none when complete.
- Gross Amount: edited value is the Base; blank / 0 -> the grade's; negative refused.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_salary_structure_precheck

Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.utils import add_months, get_first_day, getdate

from alantech_erp.setup import employee_payroll_fields as epf
from alantech_erp.setup.salary_structure_popup import (
	SalaryStructurePopupError,
	create_salary_structure_assignment,
	get_grade_details,
)

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

COMPANY = "Alantech Industries India Pvt Ltd"
PREFIX = "TEST-PRECHK"
GRADE = "L3-B3"

COMPLETE = {
	"salary_mode": "Cash",
	"pan_number": "ABCPE1234F",
	"grade": "G1",
	"payroll_cost_center": "Main - AIIPL",
	"holiday_list": "HL",
	"alt_pf_gratuity_reference_date": "2026-01-05",
	"final_confirmation_date": "2026-07-05",
	"employment_type": "Full-time",
}


class TestMissingPayrollFieldnames(TestCase):
	def test_complete(self):
		self.assertEqual(epf.missing_payroll_fieldnames(frappe._dict(COMPLETE)), [])

	def test_bank_details_first(self):
		emp = frappe._dict({**COMPLETE, "salary_mode": "Bank", "pan_number": None})
		missing = epf.missing_payroll_fieldnames(emp)
		self.assertEqual(
			[r["fieldname"] for r in missing],
			["bank_name", "alt_bank_branch", "bank_ac_no", "ifsc_code", "pan_number"],
		)
		self.assertEqual([r["bank"] for r in missing], [True, True, True, True, False])
		self.assertEqual(epf.missing_payroll_fields(emp)[-1], "PAN Number")


class TestEditableGrossAmount(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("prechk")
		self.addCleanup(frappe.db.rollback, save_point="prechk")
		self.from_date = get_first_day(add_months(getdate(), -1))
		self.gross = {r.sub_band: r.gross_amount for r in get_grade_details(GRADE)["sub_bands"]}

	def employee(self, tag):
		return frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": f"{PREFIX} {tag}",
				"company": COMPANY,
				"gender": "Female",
				"date_of_birth": "1992-03-10",
				"date_of_joining": add_months(getdate(), -24),
				"status": "Active",
				"grade": GRADE,
			}
		).insert(ignore_permissions=True)

	def create(self, emp, gross_amount):
		return create_salary_structure_assignment(
			emp.name, GRADE, "C", self.from_date, submit=0, gross_amount=gross_amount
		)

	def test_edited_gross_is_base(self):
		result = self.create(self.employee("Edit"), 54321)
		self.assertEqual(result["base"], 54321)
		self.assertEqual(frappe.db.get_value("Salary Structure Assignment", result["name"], "base"), 54321)

	def test_blank_gross_uses_grade(self):
		for value in (None, "", 0):
			with self.subTest(value=value):
				result = self.create(self.employee(f"Blank {value!r}"), value)
				self.assertEqual(result["base"], self.gross["C"])

	def test_negative_refused(self):
		with self.assertRaises(SalaryStructurePopupError):
			self.create(self.employee("Neg"), -1)
