"""Data for the Playwright UI tests of ClickUp 14yr2e597h6 and 14yr2e59611 (apps/alantech_erp/ui_tests/tests/
employee_grade.spec.js, employee_grade_form.spec.js).

Not a unittest module (no test_ prefix): the UI test calls these through bench execute; every call
commits, because the browser only sees committed data.

- setup(): UI user TEST-P11 p11.grade.hr@example.com (HR Manager, HR User), a test grade L98-B98
  (Level L98 / Band B98 created for it) with Sub Bands A and B, and a grade L99-B99 for the list's
  row delete, each with its own test Employee Category (P11 Category 98 / 99, mandatory since
  14yr2e59611) and Minimum Gross; a free category P11 Category Free. Prints them as JSON.
- grade_state(name): the grade's level, band and sub band rows, for the test's backend checks.
- teardown(): deletes every grade on a TEST level (L98, L99), those levels and bands, the test
  categories and the user.
Grades have the Default Salary Structure (mandatory since 14yr2e59611).
"""

import json

import frappe

USER = "p11.grade.hr@example.com"
PASSWORD = "P11-ui-Test#2026"
ROLES = ("HR Manager", "HR User")
LEVELS = ("L98", "L99")  # test levels
CATEGORIES = ("P11 Category 98", "P11 Category 99", "P11 Category Free")


def category(name):
	if not frappe.db.exists("Employee Category", name):
		frappe.get_doc({"doctype": "Employee Category", "employee_category": name}).insert(ignore_permissions=True)
	return name


def setup():
	frappe.set_user("Administrator")
	teardown(quiet=True)
	if not frappe.db.exists("User", USER):
		user = frappe.get_doc({"doctype": "User", "email": USER, "first_name": "P11 Grade HR", "send_welcome_email": 0,
		                       "user_type": "System User", "new_password": PASSWORD})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	frappe.get_doc("User", USER).add_roles(*ROLES)

	from alantech_erp.setup.employee_grade import create_level

	create_level("L98")
	sub_bands = frappe.get_all("Sub Band", filters={"enabled": 1}, pluck="name", order_by="name")[:3]
	category(CATEGORIES[2])
	grade = frappe.get_doc({"doctype": "Employee Grade", "alt_level": "L98", "alt_employee_category": category(CATEGORIES[0]),
	                        "alt_min_gross": 1000, "default_salary_structure": "Default Salary Structure",
	                        "alt_sub_bands": [{"sub_band": s, "gross_amount": 1000 * (i + 1)} for i, s in enumerate(sub_bands[:2])]})
	grade.insert(ignore_permissions=True)
	create_level("L99")
	to_delete = frappe.get_doc({"doctype": "Employee Grade", "alt_level": "L99", "alt_employee_category": category(CATEGORIES[1]),
	                            "alt_min_gross": 500, "default_salary_structure": "Default Salary Structure",
	                            "alt_sub_bands": [{"sub_band": sub_bands[0], "gross_amount": 500}]})
	to_delete.insert(ignore_permissions=True)
	frappe.db.commit()
	print(json.dumps({"user": USER, "password": PASSWORD, "grade": grade.name, "grade_to_delete": to_delete.name,
	                  "sub_bands": sub_bands,
	                  "categories": list(CATEGORIES)}))


def grade_state(name):
	exists = frappe.db.exists("Employee Grade", name)
	rows = frappe.get_all("Employee Grade Sub Band", filters={"parent": name, "parenttype": "Employee Grade"},
	                      fields=["sub_band", "gross_amount"], order_by="idx") if exists else []
	values = frappe.db.get_value("Employee Grade", name, ["alt_level", "alt_band", "alt_employee_category", "alt_min_gross",
	                                                     "default_salary_structure"],
	                            as_dict=True) if exists else {}
	print(json.dumps({"exists": bool(exists), "rows": rows, **(values or {})}, default=str))


def teardown(quiet=False):
	frappe.set_user("Administrator")
	for name in frappe.get_all("Employee Grade", filters={"alt_level": ["in", LEVELS]}, pluck="name"):
		frappe.delete_doc("Employee Grade", name, ignore_permissions=True, force=True)
	for level in LEVELS:
		band = frappe.db.get_value("Employee Level", level, "band")
		if frappe.db.exists("Employee Level", level):
			frappe.delete_doc("Employee Level", level, ignore_permissions=True, force=True)
		if band and frappe.db.exists("Employee Band", band):
			frappe.delete_doc("Employee Band", band, ignore_permissions=True, force=True)
	for name in CATEGORIES:
		if frappe.db.exists("Employee Category", name) and not frappe.db.exists("Employee Grade", {"alt_employee_category": name}):
			frappe.delete_doc("Employee Category", name, ignore_permissions=True, force=True)
	if frappe.db.exists("User", USER):
		frappe.delete_doc("User", USER, ignore_permissions=True, force=True)
	frappe.db.commit()
	if not quiet:
		print(json.dumps({"teardown": "done"}))
