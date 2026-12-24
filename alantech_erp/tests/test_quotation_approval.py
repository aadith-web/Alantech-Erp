# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""CRM-F07 Quotation Approval by the workflow's approval steps: approve with remarks, owner edits until
Send to Client. Band 1 (up to 1,00,000): Sales Manager. Band 2 (up to 10,00,000): + Accounts User.
Band 3 (above 10,00,000): + Managing Director Approver.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_quotation_approval

Uses test-qa-* users and a "TEST-QA" customer; everything is rolled back after each test.
"""

import frappe
from frappe.model.workflow import apply_workflow, get_transitions
from frappe.utils import add_days, nowdate

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.sales import APPROVED, PENDING_FINANCE, PENDING_LEVEL_2, PENDING_MD, REJECTED, SENT_TO_CLIENT
from alantech_erp.sales.approval_routing import set_picked_approver
from alantech_erp.sales.quotation import set_approval_remarks, set_rejection_remarks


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
	elif set(roles) - set(frappe.get_all("Has Role", filters={"parenttype": "User", "parent": email}, pluck="role")):
		frappe.get_doc("User", email).add_roles(*roles)  # a login left by an earlier run
	return email


def _first(doctype, filters=None):
	return frappe.db.get_value(doctype, filters or {}, "name")


class TestQuotationApproval(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.prepare_data(cls)

	def prepare_data(cls):
		"""Users, item and customer on the test class (also used by test_approval_delegation)."""
		from alantech_erp.sales import workflow_is_active

		if not workflow_is_active():
			raise Exception("Run bench migrate first: workflow ALT Quotation Approval is not active")
		frappe.set_user("Administrator")
		cls.owner = _user("test-qa-owner@example.com", ["Sales Engineer", "Sales User"])
		cls.other = _user("test-qa-other@example.com", ["Sales Engineer", "Sales User"])
		cls.manager = _user("test-qa-manager@example.com", ["Sales User", "Sales Manager"])
		cls.accounts = _user("test-qa-accounts@example.com", ["Accounts User"])
		cls.acc_mgr = _user("test-qa-accmgr@example.com", ["Accounts Manager"])
		cls.md = _user("test-qa-md@example.com", ["Managing Director Approver"])
		cls.company = _first("Company")
		cls.currency = frappe.get_cached_value("Company", cls.company, "default_currency")
		hsn = _first("GST HSN Code") if frappe.db.exists("DocType", "GST HSN Code") else None
		if hsn is None and frappe.db.exists("DocType", "GST HSN Code"):
			hsn = frappe.get_doc({"doctype": "GST HSN Code", "hsn_code": "998311"}).insert().name
		if not frappe.db.exists("Item", "TEST-QA-ITEM"):
			item = {
				"doctype": "Item",
				"item_code": "TEST-QA-ITEM",
				"item_group": _first("Item Group", {"is_group": 0}),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
			if hsn:
				item["gst_hsn_code"] = hsn
			frappe.get_doc(item).insert()
		cls.customer = frappe.db.get_value("Customer", {"customer_name": "TEST-QA Customer LLC"})
		if not cls.customer:
			cls.customer = (
				frappe.get_doc(
					{
						"doctype": "Customer",
						"customer_name": "TEST-QA Customer LLC",
						"customer_type": "Company",
						"customer_group": _first("Customer Group", {"is_group": 0}),
						"territory": _first("Territory", {"is_group": 0}) or _first("Territory"),
						"industry": _first("Industry Type")
						or frappe.get_doc({"doctype": "Industry Type", "industry": "TEST-QA"}).insert().name,
						"alt_tax_type": "Overseas",
						"default_currency": cls.currency,
						"mobile_no": "+971-501119901",
						"email_id": "qa@test-qa.example",
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		frappe.db.commit()

	def _quotation(self, rate=100):
		"""A quotation by the owner, submitted for approval to the manager (Level 1 picked)."""
		frappe.set_user(self.owner)
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Customer",
				"party_name": self.customer,
				"company": self.company,
				"currency": self.currency,
				"conversion_rate": 1,
				"transaction_date": nowdate(),
				"valid_till": add_days(nowdate(), 30),
				"alt_sales_manager": self.manager,
				"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": rate}],
			}
		)
		doc.insert(ignore_permissions=True)
		# reload first: the inserted object carries stale state into apply_workflow (the UI always loads it)
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Submit for Approval")
		return frappe.get_doc("Quotation", doc.name)

	def _pick(self, doc, user, by=None):
		"""The approver picked in the popup before the Approve action (approval_routing.set_picked_approver)."""
		frappe.set_user(by or self.manager)
		set_picked_approver("Quotation", doc.name, "Approve", user)

	def _approve(self, doc, user, remarks=None):
		frappe.set_user(user)
		set_approval_remarks(doc.name, remarks)
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Approve")
		return frappe.get_doc("Quotation", doc.name)

	def test_band_by_amount(self):
		frappe.set_user(self.owner)
		for rate, band, level in ((100000, 1, "Level 1"), (100001, 2, "Level 2"), (1000000, 2, "Level 2"), (1000001, 3, "Level 3")):
			doc = frappe.get_doc(
				{
					"doctype": "Quotation",
					"quotation_to": "Customer",
					"party_name": self.customer,
					"company": self.company,
					"currency": self.currency,
					"conversion_rate": 1,
					"transaction_date": nowdate(),
					"valid_till": add_days(nowdate(), 30),
					"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": rate}],
				}
			).insert(ignore_permissions=True)
			self.assertEqual((doc.alt_approval_band, doc.alt_approval_level), (band, level), rate)

	def test_approve_with_remarks_keeps_draft(self):
		doc = self._approve(self._quotation(), self.manager, "Change validity to 15 days")
		self.assertEqual(doc.workflow_state, APPROVED)
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(doc.alt_level_1_remarks, "Change validity to 15 days")
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{
					"reference_name": doc.name,
					"comment_type": "Comment",
					"content": ["like", "%validity to 15 days%"],
				},
			)
		)

	def test_owner_edits_details_not_prices(self):
		doc = self._approve(self._quotation(), self.manager, "Add payment terms")
		frappe.set_user(self.owner)
		doc.valid_till = add_days(nowdate(), 15)
		doc.terms = "50% advance"
		doc.save(ignore_permissions=True)  # details: allowed

		doc = frappe.get_doc("Quotation", doc.name)
		doc.items[0].rate = 90
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)

	def test_other_user_cannot_edit_approved(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.other)
		doc.terms = "changed by someone else"
		with self.assertRaises(frappe.PermissionError):
			doc.save(ignore_permissions=True)

	def test_send_to_client_submits_and_locks(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.owner)
		apply_workflow(doc, "Send to Client")
		doc = frappe.get_doc("Quotation", doc.name)
		self.assertEqual(doc.workflow_state, SENT_TO_CLIENT)
		self.assertEqual(doc.docstatus, 1)
		doc.terms = "after sending"
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)

	def test_reject_clears_approval_remarks(self):
		doc = self._quotation()
		frappe.set_user(self.manager)
		set_approval_remarks(doc.name, "draft remark")  # approver opened Approve, then rejected instead
		set_rejection_remarks(doc.name, "Wrong item")
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Reject")
		doc = frappe.get_doc("Quotation", doc.name)
		self.assertEqual(doc.workflow_state, REJECTED)
		self.assertFalse(doc.alt_level_1_remarks)

	def test_band_2_goes_to_accounts_manager(self):
		doc = self._quotation(rate=200000)
		self._pick(doc, self.acc_mgr)  # the popup on Approve picks the Level 2 approver
		doc = self._approve(doc, self.manager, "L1 note")
		self.assertEqual(doc.workflow_state, PENDING_LEVEL_2)
		self.assertEqual(doc.alt_level_2_user, self.acc_mgr)
		doc = self._approve(doc, self.acc_mgr, "L2 note")
		self.assertEqual(doc.workflow_state, APPROVED)
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(
			(doc.alt_level_1_remarks, doc.alt_level_2_remarks, doc.alt_level_2_approver),
			("L1 note", "L2 note", self.acc_mgr),
		)

	def test_band_3_goes_through_accounts_manager_to_managing_director(self):
		doc = self._quotation(rate=1200000)
		self._pick(doc, self.acc_mgr)  # the popup on Approve picks the Accounts Manager
		doc = self._approve(doc, self.manager, "L1 note")
		self.assertEqual(doc.workflow_state, PENDING_FINANCE)
		self._pick(doc, self.md, by=self.acc_mgr)  # the Accounts Manager picks the Managing Director
		doc = self._approve(doc, self.acc_mgr, "Accounts note")
		self.assertEqual(doc.workflow_state, PENDING_MD)
		doc = self._approve(doc, self.md, "L3 note")
		self.assertEqual(doc.workflow_state, APPROVED)
		self.assertEqual(
			(doc.alt_level_2_approver, doc.alt_level_3_remarks, doc.alt_level_3_approver),
			(self.acc_mgr, "L3 note", self.md),
		)

	def test_level_2_needs_the_level_role(self):
		doc = self._quotation(rate=200000)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError):
			set_picked_approver("Quotation", doc.name, "Approve", self.manager)  # holds Sales Manager, not Accounts User


class TestAllLevelsApprover(TestQuotationApproval):
	"""Workflow > All Levels Approved By (Role): one user approves the whole quotation."""

	ROLE = "TEST-QA All Levels"

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Role", self.ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": self.ROLE}).insert()
		workflow = frappe.get_doc("Workflow", "ALT Quotation Approval")
		workflow.alt_full_approver_role = self.ROLE
		workflow.save()
		self.boss = "test-qa-all@example.com"
		if not frappe.db.exists("User", self.boss):
			frappe.get_doc({"doctype": "User", "email": self.boss, "first_name": "All", "last_name": "Levels",
				"send_welcome_email": 0, "user_type": "System User"}).insert(ignore_permissions=True)
		frappe.get_doc("User", self.boss).add_roles(self.ROLE)

	def _actions(self, doc, user):
		frappe.set_user(user)
		return [t.action for t in get_transitions(frappe.get_doc("Quotation", doc.name))]

	def _approve_all(self, doc, user, remarks=None):
		frappe.set_user(user)
		set_approval_remarks(doc.name, remarks)
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Approve All Levels")
		return frappe.get_doc("Quotation", doc.name)

	def test_one_user_approves_every_level(self):
		doc = self._quotation(rate=2000000)
		self.assertEqual(self._actions(doc, self.boss), ["Approve All Levels", "Reject"])
		doc = self._approve_all(doc, self.boss, "Fine")
		self.assertEqual((doc.workflow_state, doc.docstatus), (APPROVED, 0))
		self.assertEqual([doc.get(f"alt_level_{n}_approver") for n in (1, 2, 3)], [self.boss] * 3)
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": doc.name, "content": ["like", "%All Levels%Fine%"]}))
		self.assertEqual(
			frappe.db.get_value("Approval Request", {"document_name": doc.name}, ["status", "acted_by"]), ("Approved", self.boss)
		)

	def test_later_step_keeps_the_first_approver(self):
		doc = self._quotation(rate=2000000)
		self._pick(doc, self.acc_mgr)
		doc = self._approve(doc, self.manager)
		doc = self._approve_all(doc, self.boss)
		self.assertEqual([doc.get(f"alt_level_{n}_approver") for n in (1, 2, 3)], [self.manager, self.boss, self.boss])

	def test_rejects_with_a_reason(self):
		doc = self._quotation()
		frappe.set_user(self.boss)
		set_rejection_remarks(doc.name, "Too low")
		apply_workflow(frappe.get_doc("Quotation", doc.name), "Reject")
		self.assertEqual(frappe.db.get_value("Quotation", doc.name, "workflow_state"), "Rejected")

	def test_others_and_the_creator_cannot(self):
		doc = self._quotation()
		self.assertEqual(self._actions(doc, self.manager), ["Approve", "Reject"])
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.owner).add_roles(self.ROLE)
		frappe.set_user(self.owner)  # Frappe leaves the button out for the creator and refuses the action
		with self.assertRaises(frappe.ValidationError):
			apply_workflow(frappe.get_doc("Quotation", doc.name), "Approve All Levels")
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.owner).remove_roles(self.ROLE)
