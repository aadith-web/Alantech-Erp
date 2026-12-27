# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The Lead's address fields make its Address (sales/lead.py address_on_update)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

FULL = {"address_line1": "12 Market Road", "city": "Angamali", "state": "Kerala", "country": "India"}


class TestLeadAddress(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("lead_address_test")
		self.addCleanup(frappe.db.rollback, save_point="lead_address_test")
		frappe.clear_messages()

	def lead(self, **values):
		doc = frappe.new_doc("Lead")
		doc.update({"first_name": "TEST-LA", "company_name": "TEST-LA Foods", **values})
		doc.flags.ignore_mandatory = True
		doc.insert()
		return doc

	def edit(self, doc, **values):
		doc = frappe.get_doc("Lead", doc.name)
		doc.update(values)
		doc.flags.ignore_mandatory = True
		doc.save()
		return doc

	def addresses(self, doc):
		names = frappe.get_all(
			"Dynamic Link", {"parenttype": "Address", "link_doctype": "Lead", "link_name": doc.name}, pluck="parent"
		)
		return [frappe.get_doc("Address", n) for n in names]

	def test_new_lead_with_an_address(self):
		(address,) = self.addresses(self.lead(**FULL))
		self.assertEqual({k: address.get(k) for k in FULL}, FULL)
		self.assertEqual((address.address_title, address.address_type), ("TEST-LA Foods", "Billing"))
		self.assertTrue(address.is_primary_address)

	def test_filled_later_and_only_once(self):
		lead = self.lead(country="India")
		self.assertFalse(self.addresses(lead))
		lead = self.edit(lead, address_line1="12 Market Road")
		self.assertFalse(self.addresses(lead))  # no City yet
		self.assertIn("City", str(frappe.get_message_log()))
		self.edit(lead, city="Angamali")
		self.edit(lead, job_title="Owner")
		self.assertEqual(len(self.addresses(lead)), 1)

	def test_fields_filled_before_this_existed(self):
		lead = self.lead()
		frappe.db.set_value("Lead", lead.name, dict(FULL))
		self.edit(lead, job_title="Owner")
		self.assertEqual(len(self.addresses(lead)), 1)

	def test_changes_follow(self):
		lead = self.lead(**FULL)
		self.edit(lead, address_line1="14 Market Road", city="Aluva")
		(address,) = self.addresses(lead)
		self.assertEqual((address.address_line1, address.city, address.state), ("14 Market Road", "Aluva", "Kerala"))
		self.edit(lead, address_line1="", state="")
		(address,) = self.addresses(lead)
		self.assertEqual((address.address_line1, address.state or ""), ("14 Market Road", ""))

	def test_deleted_address_stays_deleted(self):
		lead = self.lead(**FULL)
		self.addresses(lead)[0].delete()
		self.edit(lead, job_title="Owner")
		self.assertFalse(self.addresses(lead))
		self.edit(lead, address_line1="15 Market Road")
		self.assertEqual(len(self.addresses(lead)), 1)

	def test_refused_address_does_not_stop_the_lead(self):
		def refuse(*args, **kwargs):
			frappe.throw("State is not valid")

		with patch("alantech_erp.sales.customer.address_validate", refuse):
			lead = self.lead(**FULL)
		self.assertTrue(frappe.db.exists("Lead", lead.name))
		self.assertFalse(self.addresses(lead))
		log = frappe.get_message_log()
		self.assertEqual(len([m for m in log if "State is not valid" in str(m)]), 1)

	def test_gst_category_follows_the_country(self):
		"""Needed by India Compliance; checked without it, as the app may not be installed."""
		from alantech_erp.sales.lead import _set_gst_category

		for country, before, after in (
			("United Arab Emirates", "Unregistered", "Overseas"),
			("India", "Overseas", "Unregistered"),
			("India", "Registered Regular", "Registered Regular"),
		):
			with self.subTest(country=country, before=before):
				address = frappe._dict(country=country, gst_category=before, meta=frappe._dict(has_field=lambda f: True))
				_set_gst_category(address)
				self.assertEqual(address.gst_category, after)
