# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approval Delegation: an approver hands their approvals to another user for a period.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_approval_delegation

Uses the users and customer of test_quotation_approval; everything is rolled back after each test.
"""

from unittest.mock import patch

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, nowdate

from alantech_erp.alantech.doctype.approval_delegation.approval_delegation import user_query
from alantech_erp.sales import APPROVED, PENDING_FINANCE, PENDING_LEVEL_2, PENDING_MD
from alantech_erp.sales import approval_routing as routing
from alantech_erp.tests import test_quotation_approval as base


class TestApprovalDelegation(base.TestCase):
	_quotation = base.TestQuotationApproval._quotation

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestQuotationApproval.prepare_data(cls)
		cls.manager_2 = base._user("test-qa-manager2@example.com", ["Sales User", "Sales Manager"])
		cls.acc_2 = base._user("test-qa-accmgr2@example.com", ["Accounts Manager"])
		cls.md_2 = base._user("test-qa-md2@example.com", ["Managing Director Approver"])
		frappe.db.commit()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _delegate(self, manager, delegate, start=0, end=0, **values):
		"""Made by the approver themselves, dates in days from today."""
		frappe.set_user(manager)
		return frappe.get_doc(
			{
				"doctype": "Approval Delegation",
				"manager": manager,
				"delegate": delegate,
				"from_date": add_days(nowdate(), start),
				"to_date": add_days(nowdate(), end),
				**values,
			}
		).insert()

	def _approve(self, name, user, picked=None):
		frappe.set_user(user)
		if picked:
			routing.set_picked_approver("Quotation", name, "Approve", picked)
		apply_workflow(frappe.get_doc("Quotation", name), "Approve")
		return frappe.get_doc("Quotation", name)

	def test_level_1_goes_to_the_delegate(self):
		self._delegate(self.manager, self.manager_2)
		doc = self._quotation()
		self.assertEqual((doc.alt_sales_manager, doc.alt_level_1_user), (self.manager, self.manager_2))
		frappe.set_user(self.manager)
		self.assertRaises(Exception, apply_workflow, frappe.get_doc("Quotation", doc.name), "Approve")
		self.assertEqual(self._approve(doc.name, self.manager_2).workflow_state, APPROVED)

	def test_approval_log_names_the_delegation(self):
		delegation = self._delegate(self.manager, self.manager_2)
		doc = self._quotation()
		log = frappe.get_last_doc("Approval Request", {"document_name": doc.name})
		self.assertEqual(
			(log.approver, log.picked_approver, log.delegated, log.delegation),
			(self.manager_2, self.manager, 1, delegation.name),
		)

	def test_level_2_goes_to_the_delegate(self):
		self._delegate(self.acc_mgr, self.acc_2)
		doc = self._approve(self._quotation(rate=500000).name, self.manager, picked=self.acc_mgr)
		self.assertEqual(doc.workflow_state, PENDING_LEVEL_2)
		self.assertEqual((doc.alt_level_2_picked, doc.alt_level_2_user), (self.acc_mgr, self.acc_2))
		self.assertEqual(self._approve(doc.name, self.acc_2).workflow_state, APPROVED)

	def test_level_3_goes_to_the_delegate(self):
		self._delegate(self.md, self.md_2)
		doc = self._approve(self._quotation(rate=2000000).name, self.manager, picked=self.acc_mgr)
		self.assertEqual(doc.workflow_state, PENDING_FINANCE)
		doc = self._approve(doc.name, self.acc_mgr, picked=self.md)
		self.assertEqual((doc.workflow_state, doc.alt_level_3_user), (PENDING_MD, self.md_2))
		self.assertEqual(self._approve(doc.name, self.md_2).workflow_state, APPROVED)

	def test_pending_moves_on_the_effective_date_and_back_after(self):
		doc = self._approve(self._quotation(rate=500000).name, self.manager, picked=self.acc_mgr)
		self._delegate(self.acc_mgr, self.acc_2, start=2, end=4)
		acting = lambda: frappe.db.get_value("Quotation", doc.name, "alt_level_2_user")  # noqa: E731
		self.assertEqual(acting(), self.acc_mgr)  # not effective yet
		for day, expected in ((2, self.acc_2), (4, self.acc_2), (5, self.acc_mgr)):
			with patch.object(routing, "nowdate", return_value=add_days(nowdate(), day)):
				routing.sweep_leave_reassignments()
			self.assertEqual(acting(), expected, f"day {day}")

	def test_pending_moves_at_once_and_back_when_disabled(self):
		doc = self._quotation()
		delegation = self._delegate(self.manager, self.manager_2)
		self.assertEqual(frappe.db.get_value("Quotation", doc.name, "alt_level_1_user"), self.manager_2)
		self.assertRaises(frappe.LinkExistsError, delegation.delete)  # used: it stays in the approval log
		delegation.reload()
		delegation.enabled = 0
		delegation.save()
		self.assertEqual(frappe.db.get_value("Quotation", doc.name, "alt_level_1_user"), self.manager)

	def test_delegate_who_made_the_document_does_not_approve_it(self):
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.owner).add_roles("Sales Manager")
		self._delegate(self.manager, self.owner)
		self.assertEqual(self._quotation().alt_level_1_user, self.manager)

	def test_only_own_approvals(self):
		mine = self._delegate(self.manager, self.manager_2)
		frappe.set_user(self.acc_mgr)
		self.assertEqual(frappe.get_list("Approval Delegation"), [])
		self.assertFalse(frappe.has_permission("Approval Delegation", "read", mine.name))
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{"doctype": "Approval Delegation", "manager": self.manager, "delegate": self.manager_2,
				 "from_date": add_days(nowdate(), 30)}
			).insert()
		frappe.set_user(self.manager_2)  # the delegate reads it, but cannot change, take over or delete it
		self.assertTrue(frappe.has_permission("Approval Delegation", "read", mine.name))
		doc = frappe.get_doc("Approval Delegation", mine.name)
		doc.update({"manager": self.manager_2, "delegate": self.manager})
		self.assertRaises(frappe.PermissionError, doc.save)
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, "Approval Delegation", mine.name)

	def test_overlapping_dates_are_refused(self):
		self._delegate(self.manager, self.manager_2, 0, 5)
		self.assertRaises(frappe.ValidationError, self._delegate, self.manager, self.manager_2, 5, 9)
		self._delegate(self.manager, self.manager_2, 6, 9)

	def test_picker_offers_only_users_with_the_role(self):
		users = [r[0] for r in user_query("User", "test-qa", "name", 0, 50, {"manager": self.acc_mgr})]
		self.assertIn(self.acc_2, users)
		self.assertNotIn(self.acc_mgr, users)
		self.assertNotIn(self.manager_2, users)

	def test_one_shared_role_is_enough_and_the_rest_stays(self):
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.manager).add_roles("Accounts Manager")  # approves at two levels
		users = [r[0] for r in user_query("User", "test-qa", "name", 0, 50, {"manager": self.manager})]
		self.assertIn(self.manager_2, users)
		self.assertIn(self.acc_2, users)
		self.assertNotIn(self.md_2, users)
		self._delegate(self.manager, self.manager_2)
		self._delegate(self.manager, self.acc_2)  # the other role: another person on the same dates
		self.assertEqual(routing.active_delegate(self.manager, "Quotation", "Sales Manager"), self.manager_2)
		self.assertEqual(routing.active_delegate(self.manager, "Quotation", "Accounts Manager"), self.acc_2)

	def test_approver_is_filled_except_for_administrator(self):
		row = {"doctype": "Approval Delegation", "delegate": self.manager_2, "from_date": nowdate()}
		frappe.set_user(self.manager)
		self.assertEqual(frappe.get_doc(row).insert().manager, self.manager)
		frappe.set_user("Administrator")
		self.assertRaises(frappe.MandatoryError, frappe.get_doc(row).insert)
