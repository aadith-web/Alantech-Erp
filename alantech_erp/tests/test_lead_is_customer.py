# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""A customer is not entered as a Lead again (sales/customer_unique.py check_lead_is_not_a_customer)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.sales.customer import make_customer_from_lead
from alantech_erp.sales.lead import find_lead_conflicts

MOBILE, EMAIL, COMPANY = "+91-9847055001", "test-lic@example.com", "TEST-LIC Water LLC"


class TestLeadIsCustomer(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc(
			{
				"doctype": "Customer", "customer_name": COMPANY, "customer_type": "Company",
				"mobile_no": MOBILE, "email_id": EMAIL, "industry": frappe.get_all("Industry Type", pluck="name", limit=1)[0],
				"alt_tax_type": "Overseas", "default_currency": "AED",
			}
		)
		doc.flags.ignore_mandatory = True
		self.customer = doc.insert()

	def tearDown(self):
		frappe.db.rollback()

	def lead(self, **values):
		doc = frappe.get_doc(
			{
				"doctype": "Lead", "first_name": "TEST-LIC", "mobile_no": "+91-9847055002",
				"email_id": "test-lic-new@example.com", "enquiry_description": "x", **values,
			}
		)
		doc.flags.ignore_mandatory = True
		return doc

	def test_mobile_email_and_company_of_a_customer(self):
		for values in (
			{"mobile_no": MOBILE}, {"mobile_no": "+91-98470 55001"}, {"email_id": EMAIL.upper()}, {"company_name": COMPANY},
		):
			with self.assertRaises(frappe.DuplicateEntryError, msg=str(values)):
				self.lead(**values).insert()
		self.lead(company_name="TEST-LIC Other").insert()

	def test_disabled_customer_counts(self):
		self.customer.db_set("disabled", 1)
		self.assertRaises(frappe.DuplicateEntryError, self.lead(mobile_no=MOBILE).insert)

	def test_changed_value(self):
		doc = self.lead().insert()
		doc.mobile_no = MOBILE
		self.assertRaises(frappe.DuplicateEntryError, doc.save)

	def test_older_duplicate_is_saved_but_not_converted_until_it_is_changed(self):
		doc = self.lead().insert()
		frappe.db.set_value("Lead", doc.name, "mobile_no", MOBILE)
		doc.reload()
		doc.job_title = "Manager"
		doc.flags.ignore_mandatory = True
		doc.save()
		self.assertRaises(frappe.DuplicateEntryError, make_customer_from_lead, doc.name)
		doc.mobile_no = "+91-9847055003"
		doc.save()
		self.assertEqual(make_customer_from_lead(doc.name).lead_name, doc.name)

	def test_its_own_customer_is_no_conflict(self):
		doc = self.lead().insert()
		self.customer.db_set("lead_name", doc.name)
		doc.mobile_no = MOBILE
		doc.save()
		self.assertEqual(doc.mobile_no, MOBILE)

	def test_before_save_check(self):
		rows = find_lead_conflicts(mobile_no=MOBILE, email_id=EMAIL, company_name=COMPANY)
		self.assertEqual({(r["field"], r["customer"]) for r in rows}, {(f, self.customer.name) for f in ("mobile_no", "email_id", "company_name")})

	def converted(self):
		lead = self.lead().insert()
		self.customer.reload()
		self.customer.lead_name = lead.name
		self.customer.save()
		frappe.db.set_value("Lead", lead.name, {"mobile_no": MOBILE, "email_id": EMAIL, "company_name": COMPANY, "status": "Converted"})
		return lead.name

	def test_converted_lead_is_named_as_its_customer_only(self):
		self.converted()
		rows = find_lead_conflicts(mobile_no=MOBILE, email_id=EMAIL)
		self.assertEqual([(r["field"], r.get("customer")) for r in rows], [("mobile_no", self.customer.name), ("email_id", self.customer.name)])
		with self.assertRaises(frappe.DuplicateEntryError) as e:
			self.lead(mobile_no=MOBILE, email_id=EMAIL).insert()
		self.assertIn("Customer already exists", str(e.exception))

	def test_a_lead_that_is_no_customer_is_still_named(self):
		lead = self.lead().insert()
		rows = find_lead_conflicts(mobile_no="+91-9847055002")
		self.assertEqual([r["lead"] for r in rows], [lead.name])

	def test_contact_of_the_customer_reaches_the_lead(self):
		lead = self.converted()
		contact = frappe.get_doc("Contact", self.customer.customer_primary_contact)
		contact.phone_nos[0].phone = "+91-9847055009"
		contact.email_ids[0].email_id = "test-lic-changed@example.com"
		contact.save()
		values = frappe.db.get_value("Lead", lead, ["mobile_no", "email_id", "status", "mobile_search"], as_dict=True)
		self.assertEqual((values.mobile_no, values.email_id, values.status), ("+91-9847055009", "test-lic-changed@example.com", "Converted"))
		self.assertIn("9847055009", values.mobile_search)
		data = frappe.get_all("Version", {"ref_doctype": "Lead", "docname": lead}, pluck="data")
		self.assertTrue([d for d in data if "test-lic-changed@example.com" in d and self.customer.name in d])
		self.lead(mobile_no=MOBILE, email_id=EMAIL).insert()  # the old ones are free again

	def test_company_name_reaches_the_lead(self):
		lead = self.converted()
		self.customer.reload()
		self.customer.customer_name = "TEST-LIC Renamed LLC"
		self.customer.save()
		self.assertEqual(frappe.db.get_value("Lead", lead, ["company_name", "title"]), ("TEST-LIC Renamed LLC",) * 2)

	def test_rename_reaches_the_lead(self):
		lead = self.converted()
		frappe.defaults.set_global_default("cust_master_name", "Customer Name")
		frappe.rename_doc("Customer", self.customer.name, "TEST-LIC Dialog LLC")
		self.assertEqual(frappe.db.get_value("Lead", lead, "company_name"), "TEST-LIC Dialog LLC")
