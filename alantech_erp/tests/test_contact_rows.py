# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Contact: emails and numbers in one table (setup/contact_rows.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import contact_rows as cr

A, B, C = "+91-9847011301", "+91-9847011302", "+91-9847011303"


class TestContactRows(IntegrationTestCase):
	def setUp(self):
		cr.execute()

	def tearDown(self):
		frappe.db.rollback()

	def _new(self, *rows):
		return frappe.get_doc({"doctype": "Contact", "first_name": "TEST-CR", cr.FIELD: list(rows)}).insert()

	def _open(self, name):
		doc = frappe.get_doc("Contact", name)
		doc.run_method("onload")
		return doc

	def _view(self, doc):
		return [(r.email_id, r.phone, r.is_primary) for r in doc.get(cr.FIELD)]

	def test_saved_to_the_two_tables_only(self):
		doc = self._new({"email_id": "a@example.com", "phone": A, "is_primary": 1}, {"phone": B}, {"email_id": "c@example.com"})
		self.assertEqual((doc.email_id, doc.mobile_no, doc.phone), ("a@example.com", A, A))
		self.assertEqual([r.phone for r in doc.phone_nos], [A, B])
		self.assertEqual([r.email_id for r in doc.email_ids], ["a@example.com", "c@example.com"])
		self.assertFalse(frappe.db.count("Contact Email Number", {"parent": doc.name}))
		# the same lines when opened again
		self.assertEqual(self._view(self._open(doc.name)), [("a@example.com", A, 1), (None, B, 0), ("c@example.com", None, 0)])

	def test_change_primary_and_remove_a_row(self):
		doc = self._open(self._new({"email_id": "a@example.com", "phone": A, "is_primary": 1}, {"email_id": "b@example.com", "phone": B}).name)
		kept = doc.phone_nos[1].name
		rows = doc.get(cr.FIELD)
		rows[0].is_primary, rows[1].is_primary = 0, 1
		doc.save()
		self.assertEqual((doc.email_id, doc.mobile_no), ("b@example.com", B))
		doc = self._open(doc.name)
		doc.set(cr.FIELD, doc.get(cr.FIELD)[1:])
		doc.save()
		doc.reload()
		self.assertEqual([(r.name, r.phone) for r in doc.phone_nos], [(kept, B)])
		self.assertEqual([r.email_id for r in doc.email_ids], ["b@example.com"])

	def test_old_contact_and_landline(self):
		doc = frappe.get_doc({"doctype": "Contact", "first_name": "TEST-CR", "email_ids": [{"email_id": "x@example.com"}, {"email_id": "p@example.com", "is_primary": 1}],
			"phone_nos": [{"phone": C, "is_primary_phone": 1}, {"phone": A, "is_primary_mobile_no": 1}]}).insert()
		doc = self._open(doc.name)
		self.assertEqual(self._view(doc), [("p@example.com", A, 1), ("x@example.com", C, 0)])
		doc.save()
		self.assertEqual((doc.email_id, doc.mobile_no, doc.phone), ("p@example.com", A, C))

	def test_primary_row_with_email_only_stays_primary(self):
		doc = self._new({"email_id": "a@example.com", "phone": A}, {"email_id": "b@example.com", "is_primary": 1})
		self.assertEqual((doc.email_id, doc.mobile_no), ("b@example.com", A))
		self.assertEqual(self._view(self._open(doc.name)), [("a@example.com", A, 0), ("b@example.com", None, 1)])

	def test_background_save_keeps_everything(self):
		name = self._new({"email_id": "a@example.com", "phone": A, "is_primary": 1}).name
		doc = frappe.get_doc("Contact", name)
		doc.phone_nos[0].phone = B
		doc.append("email_ids", {"email_id": "n@example.com"})
		doc.save()
		self.assertEqual(self._view(self._open(name)), [("a@example.com", B, 1), ("n@example.com", None, 0)])

	def test_two_primary_rows_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._new({"email_id": "a@example.com", "phone": A, "is_primary": 1}, {"phone": B, "is_primary": 1})

	def test_first_row_needs_both_and_others_one(self):
		def check(*rows):
			cr.check_rows(frappe.get_doc({"doctype": "Contact", cr.FIELD: list(rows)}))

		both = {"email_id": "a@example.com", "phone": A}
		check(both)
		check(both, {"phone": B}, {"email_id": "b@example.com"})
		for rows in (({"phone": A},), ({"email_id": "a@example.com"},), ({"phone": A}, both), (both, {"email_id": " "})):
			with self.assertRaises(frappe.MandatoryError, msg=str(rows)):
				check(*rows)
