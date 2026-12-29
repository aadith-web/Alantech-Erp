"""Data for ui_tests/tests/leave_read.spec.js (called through bench execute; every call commits).

- setup(): two HR users, a user who reads applications but is not Admin / HR, and two Leave Applications, printed as JSON. The
  applications are written directly (no allocation, workflow or emails).
- approve(): saves the first application's status the way an approval does.
- teardown(): deletes all of it.
"""

import json

import frappe

PASSWORD = "Leave-Read-ui#2026"
USERS = {
	"leave.read.hr1@example.com": ("HR Manager", "HR User"),
	"leave.read.hr2@example.com": ("HR Manager", "HR User"),
	"leave.read.other@example.com": ("Finance Manager",),
}
NAMES = ["TEST-LEAVE-READ-1", "TEST-LEAVE-READ-2"]


def setup():
	teardown(quiet=True)
	for email, roles in USERS.items():
		user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "Leave Read", "send_welcome_email": 0,
			"user_type": "System User", "new_password": PASSWORD})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
		user.add_roles(*roles)
	for name in NAMES:
		doc = frappe.get_doc({"doctype": "Leave Application", "employee_name": name.title(), "status": "Open",
			"workflow_state": "Pending", "from_date": "2027-01-04", "to_date": "2027-01-05", "total_leave_days": 2,
			"posting_date": "2026-12-28", "company": frappe.db.get_value("Company", {}, "name")})
		doc.name = name
		doc.db_insert()
	frappe.db.commit()
	print(json.dumps({"users": list(USERS), "password": PASSWORD, "names": NAMES}))


def approve():
	frappe.db.set_value("Leave Application", NAMES[0], {"status": "Approved", "workflow_state": "Approved", "docstatus": 1})
	frappe.db.commit()


def teardown(quiet=False):
	frappe.set_user("Administrator")
	for name in NAMES:
		if frappe.db.exists("Leave Application", name):
			frappe.db.set_value("Leave Application", name, "docstatus", 0)
			frappe.delete_doc("Leave Application", name, ignore_permissions=True, force=True)
	for email in USERS:
		if frappe.db.exists("User", email):
			frappe.delete_doc("User", email, ignore_permissions=True, force=True)
	frappe.db.commit()
	if not quiet:
		print(json.dumps({"teardown": "done"}))
