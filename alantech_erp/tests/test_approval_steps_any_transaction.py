# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approval Steps on a workflow the user makes for any transaction (setup/approval_steps.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_approval_steps_any_transaction

Uses the data of test_quotation_approval. Making a workflow adds a field to its document, which MariaDB
cannot roll back, so the workflows are deleted at the end.
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, nowdate

from alantech_erp.setup.approval_steps import step_doctypes
from alantech_erp.setup.approval_workflow import preview
from alantech_erp.tests import test_quotation_approval as base

NAME = "TEST-AS Workflow"
STEPS = (
	(1, 0, 0, "Pending TEST-AS Manager", "Sales Manager"),
	(2, 1000, 0, "Pending TEST-AS Director", "Managing Director Approver"),
)


def _workflow(doctype, steps=STEPS, **values):
	return frappe.get_doc(
		{
			"doctype": "Workflow", "workflow_name": NAME, "document_type": doctype, "is_active": 1,
			"workflow_state_field": "workflow_state", "send_email_alert": 0, "alt_submitter_role": "Sales User",
			"alt_approval_steps": [
				dict(zip(("step_no", "band_from", "band_to", "workflow_state", "approver_role"), s, strict=True)) for s in steps
			],
			**values,
		}
	)


class TestApprovalStepsAnyTransaction(base.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestQuotationApproval.prepare_data(cls)

	def setUp(self):
		frappe.set_user("Administrator")
		self._clean()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		self._clean()

	def _clean(self):
		frappe.delete_doc("Workflow", NAME, force=True, ignore_missing=True)
		for key in ("alt_built_flows", "alt_flow_doctypes"):
			if hasattr(frappe.local, key):
				delattr(frappe.local, key)
		frappe.db.commit()

	def _order(self, rate):
		order_types = (frappe.get_meta("Sales Order").get_field("order_type").options or "").split("\n")
		return frappe.get_doc(
			{
				"order_type": next(o for o in order_types if o),
				"doctype": "Sales Order", "customer": self.customer, "company": self.company, "currency": self.currency,
				"conversion_rate": 1, "po_no": frappe.generate_hash(length=8), "po_date": nowdate(), "alt_lpo_attachment": "/files/lpo.pdf",
				"transaction_date": nowdate(), "delivery_date": add_days(nowdate(), 5),
				"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": rate, "delivery_date": add_days(nowdate(), 5)}],
			}
		)

	def _act(self, doc, action, user):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
		finally:
			frappe.set_user("Administrator")

	def test_offered_for_transactions_only(self):
		offered = step_doctypes()
		for doctype in ("Sales Order", "Sales Invoice", "Purchase Invoice", "Delivery Note", "Purchase Receipt",
			"Payment Entry", "Journal Entry", "Stock Entry", "Material Request", "Supplier Quotation", "Expense Claim"):
			self.assertIn(doctype, offered)
		for doctype in ("Customer", "Leave Application", "Appraisal", "Repost Item Valuation"):
			self.assertNotIn(doctype, offered)

	def test_steps_follow_the_amount(self):
		_workflow("Sales Order").insert()
		small, big = self._order(1000).insert(), self._order(1001).insert()
		self.assertEqual((small.alt_approval_band, big.alt_approval_band, small.workflow_state), (1, 2, "Draft"))
		for doc in (small, big):
			self.assertEqual(self._act(doc, "Submit for Approval", self.owner).workflow_state, "Pending TEST-AS Manager")
		done = self._act(small, "Approve", self.manager)
		self.assertEqual((done.workflow_state, done.docstatus), ("Approved", 1))
		waiting = self._act(big, "Approve", self.manager)
		self.assertEqual((waiting.workflow_state, waiting.docstatus), ("Pending TEST-AS Director", 0))
		self.assertRaises(Exception, self._act, big, "Approve", self.manager)
		done = self._act(big, "Approve", self.md)
		self.assertEqual((done.workflow_state, done.docstatus), ("Approved", 1))
		log = frappe.get_all("Approval Request", {"document_name": big.name}, ["status", "acted_by", "amount"], order_by="step_no")
		self.assertEqual([(r.status, r.acted_by, r.amount) for r in log],
			[("Approved", self.manager, big.base_grand_total), ("Approved", self.md, big.base_grand_total)])

	def test_amount_is_fixed_after_the_first_approval(self):
		_workflow("Sales Order").insert()
		doc = self._order(5000).insert()
		self._act(doc, "Submit for Approval", self.owner)
		self._act(doc, "Approve", self.manager)
		doc.reload()
		doc.items[0].rate = 10
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_all_levels_role(self):
		_workflow("Sales Order", alt_full_approver_role="Accounts Manager").insert()
		doc = self._order(5000).insert()
		self._act(doc, "Submit for Approval", self.owner)
		self.assertEqual(self._act(doc, "Approve All Levels", self.acc_mgr).docstatus, 1)

	def test_wrong_setup_is_refused(self):
		for doctype, steps in (
			("Quotation", STEPS),  # has its own workflow
			("Leave Application", STEPS),
			("Installation Note", STEPS),  # no amount for the limits
			("Sales Order", [(1, 0, 0, "Approved", "Sales Manager")]),
			("Sales Order", [(1, 0, 0, "Pending TEST-AS", "Sales Manager"), (2, 0, 0, "Pending TEST-AS", "Accounts Manager")]),
		):
			with self.assertRaises(frappe.ValidationError, msg=doctype):
				_workflow(doctype, steps).insert()

	def test_state_in_use_is_not_removed(self):
		workflow = _workflow("Sales Order").insert()
		doc = self._order(5000).insert()
		self._act(doc, "Submit for Approval", self.owner)
		workflow.reload()
		workflow.alt_approval_steps[0].workflow_state = "Pending TEST-AS Other"
		self.assertRaises(frappe.ValidationError, workflow.save)

	def test_preview_fills_the_tables(self):
		rows = preview(frappe.as_json(_workflow("Sales Order").as_dict()))
		self.assertEqual([s["state"] for s in rows["states"]],
			["Draft", "Pending TEST-AS Manager", "Pending TEST-AS Director", "Rejected", "Approved"])
		self.assertTrue(all(t["allowed"] for t in rows["transitions"]))
		self.assertFalse(frappe.db.exists("Workflow", NAME))
