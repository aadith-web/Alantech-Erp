# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Contact: First Name, email and phone are mandatory (setup/contact_mandatory.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_contact_mandatory
"""

import json
from types import SimpleNamespace
from unittest.mock import patch

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.setup import contact_mandatory as cm
from alantech_erp.setup.saved_by_user import saved_by_user

FULL = {
	"first_name": "TEST-CM",
	"email_ids": [{"email_id": "test-cm@example.com", "is_primary": 1}],
	"phone_nos": [{"phone": "+91-9847011223", "is_primary_mobile_no": 1}],
}


class TestContactMandatory(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		cm.execute()

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()

	def _save_as_user(self, **values):
		doc = {"doctype": "Contact", **values}
		frappe.local.form_dict = frappe._dict(doc=json.dumps(doc))
		return frappe.get_doc(doc).insert()

	def test_each_field_is_needed(self):
		for field in (*cm.MANDATORY, *cm.TABLES):
			with self.assertRaises(frappe.MandatoryError, msg=field):
				self._save_as_user(**{k: v for k, v in FULL.items() if k != field})

	def test_complete_contact_is_saved(self):
		doc = self._save_as_user(**FULL)
		self.assertEqual((doc.email_id, doc.mobile_no), ("test-cm@example.com", "+91-9847011223"))

	def test_first_number_is_primary_when_none_is_ticked(self):
		numbers = [{"phone": "+91-9847011223"}, {"phone": "+91-9847011224"}]
		doc = self._save_as_user(**{**FULL, "phone_nos": numbers})
		self.assertEqual((doc.phone, doc.mobile_no), ("+91-9847011223", "+91-9847011223"))
		numbers[1]["is_primary_mobile_no"] = 1  # the user's own choice stays
		doc = self._save_as_user(**{**FULL, "phone_nos": numbers})
		self.assertEqual((doc.phone, doc.mobile_no), ("", "+91-9847011224"))

	def test_new_user_without_phone_still_gets_a_contact(self):
		user = {"doctype": "User", "email": "test-cm-user@example.com", "first_name": "TEST-CM User", "send_welcome_email": 0}
		frappe.local.form_dict = frappe._dict(doc=json.dumps(user))
		frappe.get_doc(user).insert()
		self.assertTrue(frappe.db.exists("Contact", {"email_id": user["email"]}))

	def test_lead_with_email_only_still_saves(self):
		lead = frappe.get_doc({"doctype": "Lead", "first_name": "TEST-CM Lead", "email_id": "test-cm-lead@example.com",
			"enquiry_description": "TEST-CM"})
		frappe.local.form_dict = frappe._dict(doc=lead.as_json())
		lead.insert(ignore_mandatory=True)
		self.assertTrue(frappe.db.exists("Contact", {"email_id": lead.email_id}))

	def test_rest_paths(self):
		for path, expected in (
			("/api/resource/Contact", True),
			("/api/resource/Contact/Someone", True),
			("/api/v2/document/Contact", True),
			("/api/resource/Contact%20Us%20Settings", False),
			("/api/resource/Contact Us Settings", False),
			("/api/resource/Lead", False),
		):
			with patch.object(frappe.local, "request", SimpleNamespace(path=path), create=True):
				self.assertEqual(saved_by_user("Contact"), expected, path)
