# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee list Uniform Status & Kit and status cards (setup/employee_uniform_status.py).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_uniform_status

Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_months, getdate, today

from alantech_erp.setup.employee_uniform_status import (
	DUE, ISSUED, NOT_ISSUED, employee_status_counts, mark_due_for_reissue, update_employee,
)

SETTINGS = "Uniform Issue Settings"


class IntegrationTestEmployeeUniformStatus(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("uni_status")
		self.addCleanup(frappe.db.rollback, save_point="uni_status")
		self.employee = frappe.db.get_value("Employee", {"status": "Active"}, "name")
		frappe.db.delete("Employee Uniform Issue", {"employee": self.employee})
		frappe.db.set_single_value(SETTINGS, "uniform_reissue_months", 0)

	def issue(self, issue_date, rows):
		emp = frappe.db.get_value("Employee", self.employee, ["company", "employee_name"], as_dict=True)
		doc = frappe.get_doc({"doctype": "Employee Uniform Issue", "naming_series": "EUI-.YYYY.-.#####",
			"employee": self.employee, "employee_name": emp.employee_name, "company": emp.company,
			"issue_date": issue_date, "docstatus": 1,
			"items": [{"item_code": code, "item_name": name, "size": size, "qty": qty} for code, name, size, qty in rows]})
		doc.set_new_name()
		doc.db_insert()
		for row in doc.items:
			row.parent, row.parenttype, row.parentfield = doc.name, doc.doctype, "items"
			row.docstatus = 1
			row.set_new_name()
			row.db_insert()
		return doc.name

	def values(self):
		return frappe.db.get_value("Employee", self.employee, ["alt_uniform_status", "alt_uniform_issue", "alt_uniform_issue_date", "alt_uniform_qty",
			"alt_uniform_size", "alt_uniform_kit", "alt_uniform_due_date"], as_dict=True)

	def test_not_issued(self):
		update_employee(self.employee)
		self.assertEqual(self.values().alt_uniform_status, NOT_ISSUED)

	def test_latest_issue_summarised(self):
		self.issue(add_days(today(), -400), [("U1", "Old Shirt", "M", 1)])
		latest = self.issue(add_days(today(), -10), [("U2", "Safety Shirt", "L", 2), ("U3", "Cargo Pant", "L", 2),
			("U4", "Safety Boots", "", 1)])
		update_employee(self.employee)
		v = self.values()
		self.assertEqual((v.alt_uniform_status, v.alt_uniform_issue, v.alt_uniform_qty, v.alt_uniform_size),
			(ISSUED, latest, 5, "L"))
		self.assertEqual(v.alt_uniform_kit, "2x Safety Shirt, 2x Cargo Pant, 1x Safety Boots")
		self.assertIsNone(v.alt_uniform_due_date)
		# the Employee list's row menu reads it (Request Uniform Reissue within the reissue timeframe)
		self.assertEqual(str(v.alt_uniform_issue_date), add_days(today(), -10))

	def test_due_for_reissue(self):
		frappe.db.set_single_value(SETTINGS, "uniform_reissue_months", 12)
		issued_on = add_months(today(), -12)
		self.issue(issued_on, [("U2", "Safety Shirt", "L", 2)])
		update_employee(self.employee)
		v = self.values()
		self.assertEqual((v.alt_uniform_status, getdate(v.alt_uniform_due_date)), (DUE, getdate(add_months(issued_on, 12))))

	def test_daily_job_marks_due(self):
		self.issue(add_days(today(), -30), [("U2", "Safety Shirt", "L", 2)])
		update_employee(self.employee)
		frappe.db.set_value("Employee", self.employee, "alt_uniform_due_date", today())  # the date has come
		frappe.db.set_single_value(SETTINGS, "uniform_reissue_months", 1)
		mark_due_for_reissue()
		self.assertEqual(self.values().alt_uniform_status, DUE)

	def test_status_counts_ignore_status_filter(self):
		counts = employee_status_counts(frappe.as_json([["Employee", "status", "=", "Active"]]))
		self.assertEqual(counts["total"], frappe.db.count("Employee"))
		self.assertEqual(counts["Active"], frappe.db.count("Employee", {"status": "Active"}))
		company = frappe.db.get_value("Employee", self.employee, "company")
		counts = employee_status_counts(frappe.as_json([["Employee", "company", "=", company]]))
		self.assertEqual(counts["total"], frappe.db.count("Employee", {"company": company}))
