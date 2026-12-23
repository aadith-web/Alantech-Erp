# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer address / phone problems shown while a Quotation or Sales Order is filled in (sales/party_check.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_party_check
"""

import frappe

from alantech_erp.sales.customer import check_tax_details
from alantech_erp.sales.party_check import get_party_problems
from alantech_erp.tests.test_customer_rules import _customer

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestPartyCheck(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.customer = _customer("TEST-PC One", "+91-9847066101", "test-pc1@example.com").insert(ignore_permissions=True).name
		frappe.db.set_value("Customer", self.customer, {"alt_tax_type": "Local", "customer_type": "Individual"})

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _address(self, customer, country="India"):
		return frappe.get_doc({"doctype": "Address", "address_title": "TEST-PC", "address_type": "Billing", "address_line1": "x",
			"city": "Kochi", "state": "Kerala", "country": country, "pincode": "682001",
			"links": [{"link_doctype": "Customer", "link_name": customer}]}).insert(ignore_permissions=True).name

	def _text(self, problems, key):
		return frappe.utils.strip_html(" ".join(problems.get(key) or []))

	def test_missing_address_is_told_before_approval(self):
		self.assertRaises(frappe.ValidationError, check_tax_details, self.customer)  # what approval would say
		for doctype in ("Quotation", "Sales Order"):
			problems = get_party_problems(doctype, self.customer)
			self.assertIn("needs an address", self._text(problems, "stops"))
			self.assertEqual(len(problems["stops"]), 1)

	def test_nothing_to_say_when_complete(self):
		address = self._address(self.customer)
		contact = frappe.db.get_value("Dynamic Link", {"parenttype": "Contact", "link_name": self.customer}, "parent")
		self.assertEqual(
			get_party_problems("Quotation", self.customer, customer_address=address, contact_person=contact, contact_mobile="+91-9847066101"), {}
		)

	def test_phone_numbers(self):
		address = self._address(self.customer)
		ask = lambda **k: get_party_problems("Sales Order", self.customer, customer_address=address, **k)  # noqa: E731
		self.assertIn("not a valid phone number", self._text(ask(contact_mobile="call me"), "stops"))
		self.assertIn("country code", self._text(ask(contact_mobile="9847066101"), "notes"))
		self.assertFalse(ask(contact_mobile="9847066101")["stops"])
		frappe.db.set_value("Customer", self.customer, "mobile_no", None)
		self.assertIn("no phone number", self._text(ask(), "notes"))

	def test_address_of_another_customer(self):
		other = _customer("TEST-PC Two", "+91-9847066102", "test-pc2@example.com").insert(ignore_permissions=True).name
		self._address(self.customer)
		wrong = self._address(other, "United Arab Emirates")
		self.assertIn("does not belong", self._text(get_party_problems("Quotation", self.customer, customer_address=wrong), "stops"))

	def test_only_for_who_may_read_the_customer(self):
		from alantech_erp.tests.test_quotation_approval import _user

		frappe.set_user(_user("test-pc-nobody@example.com", ["Employee"]))
		self.assertEqual(get_party_problems("Quotation", self.customer), {})
