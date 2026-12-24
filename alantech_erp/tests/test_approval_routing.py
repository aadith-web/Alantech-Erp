# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approver picker and leave cover for all approval workflows (sales/approval_routing.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_approval_routing

Uses test-ar-* users; everything is rolled back after each test.
"""

import frappe
from frappe.utils import add_days, nowdate

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.sales.approval_routing import active_delegate, check_candidate, effective_approver


def _user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": r} for r in roles],
			}
		).insert(ignore_permissions=True)
	return email


def _delegation(manager, delegate, start, end):
	return frappe.get_doc(
		{
			"doctype": "Approval Delegation",
			"manager": manager,
			"delegate": delegate,
			"from_date": start,
			"to_date": end,
			"reason": "Leave",
		}
	).insert(ignore_permissions=True)


class TestApprovalRouting(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.manager = _user("test-ar-manager@example.com", ["Sales User", "Sales Manager"])
		cls.cover = _user("test-ar-cover@example.com", ["Sales User", "Sales Manager"])
		cls.engineer = _user("test-ar-engineer@example.com", ["Sales User"])

	def test_cover_applies_only_within_dates(self):
		_delegation(self.manager, self.cover, add_days(nowdate(), -2), add_days(nowdate(), 2))
		self.assertEqual(active_delegate(self.manager), self.cover)
		self.assertEqual(effective_approver(self.manager), self.cover)
		self.assertIsNone(active_delegate(self.manager, on=add_days(nowdate(), 10)))
		self.assertEqual(effective_approver(self.cover), self.cover)  # no cover for the cover person

	def test_cover_must_hold_same_role(self):
		with self.assertRaises(frappe.ValidationError):
			_delegation(self.manager, self.engineer, nowdate(), add_days(nowdate(), 1))

	def test_cover_dates_must_be_in_order(self):
		with self.assertRaises(frappe.ValidationError):
			_delegation(self.manager, self.cover, add_days(nowdate(), 3), nowdate())

	def test_candidate_needs_role_and_not_the_creator(self):
		check_candidate(self.manager, "Sales Manager", owner=self.engineer)
		with self.assertRaises(frappe.ValidationError):
			check_candidate(self.engineer, "Sales Manager")
		with self.assertRaises(frappe.ValidationError):
			check_candidate(self.manager, "Sales Manager", owner=self.manager)
