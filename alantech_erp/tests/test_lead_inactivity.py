# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Leads without recent tasks or activities (sales/lead_inactivity.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_lead_inactivity
"""

import frappe
from frappe.utils import add_days, now_datetime, nowdate

from alantech_erp.sales import lead_inactivity as li

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestLeadInactivity(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.count = 0
		self.configure()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_document_cache(li.SETTINGS, li.SETTINGS)

	def configure(self, enabled=1, days=30, warn=7):
		for field, value in ((li.ENABLED, enabled), (li.DAYS, days), (li.WARN, warn)):
			frappe.db.set_single_value(li.SETTINGS, field, value)
		frappe.clear_document_cache(li.SETTINGS, li.SETTINGS)

	def lead(self, age, status="Open"):
		self.count += 1
		doc = frappe.get_doc({
			"doctype": "Lead", "first_name": f"TEST-LI {self.count}", "status": status,
			"email_id": f"test-li-{self.count}@example.com", "enquiry_description": "TEST-LI",
		}).insert(ignore_mandatory=True)
		old = add_days(now_datetime(), -age)
		frappe.db.set_value("Lead", doc.name, {"creation": old, li.STATUS_CHANGED_ON: old}, update_modified=False)
		frappe.db.delete("ToDo", {"reference_type": "Lead", "reference_name": doc.name})  # an assignment rule's
		return doc.name

	def activity(self, lead, days, activity_type="Note", **values):
		when = add_days(now_datetime(), days)
		return frappe.get_doc({
			"doctype": "Sales Activity", "activity_type": activity_type, "subject": "TEST-LI", "reference_doctype": "Lead",
			"reference_name": lead, "activity_owner": "Administrator", "activity_date": when, **values,
		}).insert(ignore_permissions=True)

	def status(self, lead):
		return frappe.db.get_value("Lead", lead, "status")

	def test_moved_after_the_days_and_not_before(self):
		old, edge, recent = self.lead(45), self.lead(30), self.lead(29)
		li.move_inactive_leads()
		self.assertEqual([self.status(n) for n in (old, edge, recent)], ["Inactive", "Inactive", "Open"])
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": old, "comment_type": "Info", "content": ["like", "%from Open to Inactive%"]}))

	def test_recent_or_planned_activity_keeps_the_lead(self):
		noted, planned, stale, todo, commented = (self.lead(60) for _i in range(5))
		note = self.activity(noted, -5)
		note.db_set("completed_on", add_days(now_datetime(), -5))
		self.activity(planned, 20, "Meeting")
		past = self.activity(stale, -40)
		past.db_set("completed_on", add_days(now_datetime(), -40))
		frappe.get_doc({"doctype": "ToDo", "reference_type": "Lead", "reference_name": todo, "description": "TEST-LI",
			"date": add_days(nowdate(), 3), "allocated_to": "Administrator"}).insert()
		frappe.get_doc("Lead", commented).add_comment("Comment", "TEST-LI")
		li.move_inactive_leads()
		self.assertEqual([self.status(n) for n in (noted, planned, stale, todo, commented)], ["Open", "Open", "Inactive", "Open", "Open"])

	def test_finished_leads_and_switched_off(self):
		converted, parked, lead = self.lead(90, "Do Not Contact"), self.lead(90, "Contact in Future"), self.lead(90)
		self.configure(enabled=0)
		self.assertEqual(li.move_inactive_leads(), [])
		self.assertEqual(self.status(lead), "Open")
		self.assertEqual(li.list_state(frappe.as_json([lead])), {})
		self.configure()
		li.move_inactive_leads()
		self.assertEqual([self.status(n) for n in (converted, parked, lead)], ["Do Not Contact", "Contact in Future", "Inactive"])

	def test_lead_put_back_by_a_person_starts_again(self):
		name = self.lead(90)
		li.move_inactive_leads()
		doc = frappe.get_doc("Lead", name)
		self.assertEqual(doc.status, "Inactive")
		doc.status = "Open"
		doc.flags.ignore_mandatory = True
		doc.save()
		li.move_inactive_leads()
		self.assertEqual(self.status(name), "Open")

	def test_list_state(self):
		fresh, before, close, last_day = self.lead(5), self.lead(22), self.lead(23), self.lead(29)
		gone = self.lead(1, "Inactive")
		state = li.list_state(frappe.as_json([fresh, before, close, last_day, gone]))
		self.assertEqual({n: s["state"] for n, s in state.items()}, {close: "warning", last_day: "warning", gone: "inactive"})
		self.assertEqual([state[close]["days_left"], state[last_day]["days_left"]], [7, 1])

	def test_settings_are_checked(self):
		doc = frappe.get_doc(li.SETTINGS)
		for days, warn in ((0, 0), (10, 10), (10, 20)):
			doc.update({li.ENABLED: 1, li.DAYS: days, li.WARN: warn})
			self.assertRaises(frappe.ValidationError, li.validate_settings, doc)
		doc.update({li.DAYS: 10, li.WARN: 3})
		li.validate_settings(doc)
