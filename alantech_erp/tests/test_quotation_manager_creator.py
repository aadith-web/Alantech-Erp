# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""A Sales Manager makes a quotation: another Sales Manager approves it (setup/approval_workflow.py
alt_submitter_role_2, sales/approval_routing.py other_approver)."""

import frappe
from frappe.model.workflow import apply_workflow, get_transitions

from alantech_erp.sales import APPROVED, PENDING_MANAGER, SENT_TO_CLIENT
from alantech_erp.sales.approval_routing import approver_query, next_picker, other_approver, set_picked_approver
from alantech_erp.sales.quotation import assign_approvers
from alantech_erp.setup.approval_workflow import SUBMITTER_2_FIELD, sync_workflow
from alantech_erp.tests.test_quotation_approval import TestQuotationApproval as Base
from alantech_erp.tests.test_quotation_approval import _user

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestManagerCreator(TestCase):
	_quotation = Base._quotation
	_approve = Base._approve
	_pick = Base._pick

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		Base.prepare_data(cls)
		cls.manager_2 = _user("test-qa-manageronly@example.com", ["Sales Manager"])  # no Sales User role
		frappe.db.commit()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _actions(self, doc, user):
		frappe.set_user(user)
		return [t.action for t in get_transitions(frappe.get_doc("Quotation", doc.name))]

	def test_users_are_what_the_tests_need(self):
		self.assertNotIn("Sales User", frappe.get_roles(self.manager_2))

	def _by_manager(self, owner, approver):
		self.owner, self.manager = owner, approver
		return self._quotation()

	def test_manager_without_sales_user_role_submits_to_another(self):
		first = self.manager
		doc = self._by_manager(self.manager_2, first)
		self.assertEqual((doc.workflow_state, doc.alt_level_1_user), (PENDING_MANAGER, first))
		self.assertEqual(self._actions(doc, self.owner), [])  # not their own
		doc = self._approve(doc, first)
		self.assertEqual((doc.workflow_state, doc.alt_level_1_approver), (APPROVED, first))
		self.assertEqual(self._actions(doc, self.owner), ["Send to Client"])

	def test_manager_with_both_roles_has_one_button(self):
		frappe.set_user(self.manager)
		doc = self._by_manager(self.manager, self.manager_2)
		self.assertEqual(doc.alt_level_1_user, self.manager_2)
		doc = self._approve(doc, self.manager_2)
		self.assertEqual(self._actions(doc, self.owner), ["Send to Client"])

	def test_own_name_is_refused_and_not_offered(self):
		doc = self._by_manager(self.manager_2, self.manager)
		doc.db_set({"workflow_state": "Draft", "alt_sales_manager": self.manager_2})
		frappe.set_user(self.manager_2)
		picker = next_picker("Quotation", doc.name, "Submit for Approval")
		self.assertTrue(picker["another"])
		self.assertIsNone(picker["default"])
		with self.assertRaises(frappe.ValidationError):
			set_picked_approver("Quotation", doc.name, "Submit for Approval", self.manager_2)
		found = [r[0] for r in approver_query("User", "test-qa", "name", 0, 50, {"role": "Sales Manager", "exclude": picker["exclude"]})]
		self.assertIn(self.manager, found)
		self.assertNotIn(self.manager_2, found)

	def test_prefill_for_a_manager(self):
		doc = frappe._dict(owner=self.manager_2, alt_sales_manager=self.manager_2, doctype="Quotation")
		assign_approvers(doc)
		self.assertNotEqual(doc.alt_sales_manager, self.manager_2)
		self.assertEqual(doc.alt_sales_manager, other_approver("Sales Manager", self.manager_2))

	def test_sales_user_flow_is_unchanged(self):
		doc = self._quotation()
		self.assertEqual(doc.alt_level_1_user, self.manager)
		self.assertEqual(self._actions(doc, self.manager_2), [])  # only the picked manager
		doc = self._approve(doc, self.manager)
		self.assertEqual(self._actions(doc, self.manager_2), [])
		self.assertEqual(self._actions(doc, self.owner), ["Send to Client"])

	def test_role_taken_out_stays_out(self):
		workflow = frappe.get_doc("Workflow", "ALT Quotation Approval")
		self.assertEqual(workflow.get(SUBMITTER_2_FIELD), "Sales Manager")
		workflow.set(SUBMITTER_2_FIELD, None)
		workflow.save()
		sync_workflow("Quotation")
		workflow.reload()
		self.assertFalse(workflow.get(SUBMITTER_2_FIELD))
		self.assertFalse([s for s in workflow.states if s.state == "Draft" and s.allow_edit == "Sales Manager"])
