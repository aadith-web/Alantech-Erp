# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Who changed what (setup/change_log.py): tracking on, system status changes logged, get_changes.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_change_log
"""

import frappe

from alantech_erp.setup.change_log import get_changes, set_value
from alantech_erp.tests import test_quotation_approval as base


class TestChangeLog(base.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.user = base._user("test-qa-owner@example.com", ["Sales Engineer", "Sales User"])
		self.lead = frappe.get_doc({
			"doctype": "Lead", "first_name": "TEST-CL", "company_name": "TEST-CL Co", "status": "Interested",
			"email_id": "cl@test-cl.example", "mobile_no": "+91-9847011223", "enquiry_description": "x", "notes": [{"note": "first call"}],
		}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _lines(self):
		return [(c["by"], line.get("label"), line.get("old"), line.get("new"))
			for c in get_changes("Lead", self.lead.name)["changes"] for line in c["lines"]]

	def test_tracking_is_on(self):
		for doctype in ("Lead", "Opportunity", "Quotation", "Contact", "Task"):
			self.assertTrue(frappe.get_meta(doctype).track_changes, doctype)

	def test_edit_names_the_user_and_both_values(self):
		self.lead.city = "Kochi"
		self.lead.save(ignore_version=False)
		self.lead.city = "Thrissur"
		self.lead.save(ignore_version=False)
		me = frappe.utils.get_fullname("Administrator")
		self.assertEqual(self._lines()[:2], [(me, "City", "Kochi", "Thrissur"), (me, "City", "", "Kochi")])

	def test_status_set_by_the_system(self):
		frappe.set_user(self.user)
		doc = frappe.get_doc("Lead", self.lead.name)
		doc.status = "Converted"  # as set_status does before db_set
		doc.db_set("status", "Converted")
		doc.db_set("status", "Converted")  # no change, no line
		frappe.set_user("Administrator")
		self.assertEqual(self._lines(), [(frappe.utils.get_fullname(self.user), "Status", "Interested", "Converted")])

	def test_set_value_says_where_it_came_from(self):
		set_value("Lead", self.lead.name, {"status": "Open"}, via=("Quotation", "QTN-1"))
		change = get_changes("Lead", self.lead.name)["changes"][0]
		self.assertIn("QTN-1", change["via"])

	def test_needs_read_permission(self):
		frappe.set_user(base._user("test-qa-accounts@example.com", ["Accounts User"]))
		self.assertRaises(frappe.PermissionError, get_changes, "Lead", self.lead.name)


class TestLeadStatusByHand(TestChangeLog):
	"""Deal, Quotation, Lost Quotation, Converted only with their document (sales/lead.py check_status_by_hand)."""

	def test_not_by_hand(self):
		for status in ("Opportunity", "Quotation", "Lost Quotation", "Converted"):
			doc = frappe.get_doc("Lead", self.lead.name)
			doc.status = status
			with self.assertRaisesRegex(frappe.ValidationError, "cannot be selected", msg=status):
				doc.save()
		doc = frappe.get_doc("Lead", self.lead.name)
		doc.status = "Interested"
		doc.save()
		self.assertEqual(doc.status, "Interested")

	def test_a_new_lead_cannot_start_with_one(self):
		doc = frappe.copy_doc(self.lead)
		doc.update({"status": "Converted", "email_id": "cl2@test-cl.example", "mobile_no": "+91-9847011224"})
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be selected"):
			doc.insert(ignore_permissions=True)

	def test_set_by_the_customer(self):
		customer = frappe.get_doc({"doctype": "Customer", "customer_name": "TEST-CL Customer", "lead_name": self.lead.name})
		customer.db_insert()
		customer.update_lead_status()
		self.assertEqual(frappe.db.get_value("Lead", self.lead.name, "status"), "Converted")
		self.assertIn("TEST-CL Customer", get_changes("Lead", self.lead.name)["changes"][0]["via"])

	def test_an_old_converted_lead_can_be_saved_and_put_back(self):
		self.lead.db_set("status", "Converted")
		doc = frappe.get_doc("Lead", self.lead.name)
		doc.job_title = "Manager"
		doc.save()
		doc.status = "Open"
		doc.save()
		self.assertEqual(frappe.db.get_value("Lead", doc.name, "status"), "Open")
