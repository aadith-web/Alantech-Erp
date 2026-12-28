"""Data for ui_tests/tests/lead_activities.spec.js (called through bench execute; every call commits).

- setup(): a sales manager and one Lead, printed as JSON. The Lead is written directly (no number of the
  Lead series is used, no Contact, no emails).
- teardown(): deletes both, with the tasks and events the test made on the Lead.
"""

import json

import frappe

PASSWORD = "Lead-Activities-ui#2026"
USER = "lead.activities.ui@example.com"
LEAD = "TEST-LEAD-ACTIVITIES-1"


def setup():
	teardown(quiet=True)
	user = frappe.get_doc({"doctype": "User", "email": USER, "first_name": "Lead Activities", "send_welcome_email": 0,
		"user_type": "System User", "new_password": PASSWORD})
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)
	user.add_roles("Sales Manager", "Sales User")
	lead = frappe.get_doc({"doctype": "Lead", "first_name": "Activities", "lead_name": "Activities Test", "status": "Lead",
		"lead_owner": USER, "company": frappe.db.get_value("Company", {}, "name")})
	lead.name = LEAD
	lead.owner = USER
	lead.db_insert()
	frappe.db.commit()
	print(json.dumps({"user": USER, "password": PASSWORD, "lead": LEAD}))


def teardown(quiet=False):
	frappe.set_user("Administrator")
	for name in frappe.get_all("ToDo", filters={"reference_type": "Lead", "reference_name": LEAD}, pluck="name"):
		frappe.delete_doc("ToDo", name, ignore_permissions=True, force=True)
	events = frappe.get_all("Event Participants", filters={"reference_doctype": "Lead", "reference_docname": LEAD}, pluck="parent")
	for name in set(events):
		frappe.delete_doc("Event", name, ignore_permissions=True, force=True)
	if frappe.db.exists("Lead", LEAD):
		frappe.delete_doc("Lead", LEAD, ignore_permissions=True, force=True)
	if frappe.db.exists("User", USER):
		frappe.delete_doc("User", USER, ignore_permissions=True, force=True)
	frappe.db.commit()
	if not quiet:
		print(json.dumps({"teardown": "done"}))
