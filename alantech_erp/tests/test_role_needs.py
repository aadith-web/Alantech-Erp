# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Every designation can do the work its role profile and the workflows give it (setup/role_needs.py), and
nothing past it (sales/workflow_guard.py). The users here have a designation's Role Profile, as on the site.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_role_needs
"""

from unittest.mock import patch

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, cint, nowdate

from alantech_erp.sales import workflow_guard
from alantech_erp.setup import designation_roles as dr
from alantech_erp.setup import role_needs
from alantech_erp.tests import test_quotation_approval as base

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

AUTOMATIC = {"All", "Desk User", "Guest"}


def _user(designation):
	email = f"test-rn-{frappe.scrub(designation).replace('_', '-')}@example.com"
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": f"TEST-RN {designation}", "send_welcome_email": 0}).insert(
			ignore_permissions=True
		)
	user = frappe.get_doc("User", email)
	user.set("role_profiles", [{"role_profile": designation}])
	user.save(ignore_permissions=True)
	return email


class TestRoleNeeds(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.spec = dr.load_spec()
		cls.designations = dr._designations(cls.spec)
		if len(cls.designations) < 40:
			raise cls.skipTest(cls, "designations not set up")

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _can(self, doctype, roles, right):
		return any(p.get(right) for p in frappe.get_meta(doctype).permissions if p.role in roles and not p.permlevel)

	def test_party_forms_come_with_addresses(self):
		for designation in ("Sales Engineer", "Sales Manager", "Sales Co-ordinator", "Marketing Executive"):
			roles = set(dr.profile_roles(designation))
			for right in ("read", "write", "create"):
				self.assertTrue(self._can("Address", roles, right), (designation, right))

	def test_every_workflow_step_is_possible(self):
		wrong = []
		for name in frappe.get_all("Workflow", filters={"is_active": 1}, pluck="name"):
			workflow = frappe.get_doc("Workflow", name)
			status = {s.state: cint(s.doc_status) for s in workflow.states}
			for step in workflow.transitions:
				right = {1: "submit", 2: "cancel"}.get(status[step.next_state], "write")
				holders = [d for d in self.designations if step.allowed in dr.profile_roles(d)]
				if not holders:
					wrong.append(f"{name}: nobody has {step.allowed}")
				for d in holders:
					if not self._can(workflow.document_type, set(dr.profile_roles(d)) | AUTOMATIC, right):
						wrong.append(f"{name}: {d} cannot {step.action} ({right})")
		self.assertFalse(sorted(set(wrong)))
		self.assertFalse(role_needs.approver_roles_without_designation(self.designations))

	def test_required_links_can_be_picked(self):
		wrong = set()
		for d in self.designations:
			roles = set(dr.profile_roles(d)) | AUTOMATIC
			for doctype, words in self.spec[d]["doctypes"].items():
				if not {"write", "create"} & set(words) or not frappe.db.exists("DocType", doctype):
					continue
				for target in role_needs._link_targets(doctype)[0]:
					if not (self._can(target, roles, "select") or self._can(target, roles, "read")):
						wrong.add(f"{d}: {doctype} > {target}")
		self.assertFalse(wrong)

	def test_nothing_gives_create_or_delete(self):
		for doctype, roles in role_needs.collect(self.spec, self.designations).items():
			for role, rights in roles.items():
				if doctype in role_needs.ADMIN_DELETES and role == "System Manager":
					self.assertEqual(rights & {"create", "delete"}, {"delete"})  # admin deletes a Lead
					continue
				if doctype in role_needs.ASSET_RIGHTS.get(role, {}):
					continue
				if doctype in role_needs.CRM_DOCTYPES and role in role_needs.CRM_ROLES:
					continue
				if doctype == "Address":
					rights = rights - {"create"}  # with a Lead or Customer form (PARTY_FORMS)
				self.assertFalse(rights & {"create", "delete", "import", "export", "share"}, f"{doctype} {role}")

	def test_sales_director_has_every_crm_doctype(self):
		for doctype in role_needs.CRM_DOCTYPES:
			if not frappe.db.exists("DocType", doctype):
				continue
			for right in ("read", "write", "create", "delete"):
				self.assertTrue(self._can(doctype, {"Sales Director"}, right), f"{doctype} {right}")
		self.assertFalse(self._can("Commission Ledger Entry", {"Sales Director"}, "create"))

	def _quotation(self, owner):
		self.customer = self.company = None
		base.TestQuotationApproval.prepare_data(self)
		manager = _user("Sales Manager")
		frappe.set_user(owner)
		doc = frappe.get_doc({"doctype": "Quotation", "quotation_to": "Customer", "party_name": self.customer, "company": self.company,
			"currency": self.currency, "conversion_rate": 1, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			"alt_sales_manager": manager, "items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": 100}]})
		return doc, manager

	def test_sales_roles_send_revise_and_amend(self):
		for designation in ("Sales Engineer", "Sales Co-ordinator", "Proposal Engineer", "Marketing Executive", "Aftersales Coordinator", "Sales Manager"):
			with self.subTest(designation):
				frappe.set_user("Administrator")
				user = _user(designation)
				doc, _manager = self._quotation(user)
				doc.insert(ignore_permissions=True)
				frappe.db.set_value("Quotation", doc.name, {"workflow_state": "Approved", "owner": user})
				doc = apply_workflow(frappe.get_doc("Quotation", doc.name), "Send to Client")
				self.assertEqual((doc.docstatus, doc.workflow_state), (1, "Sent to Client"))
				doc = apply_workflow(doc, "Client Requested Revision")
				self.assertEqual((doc.docstatus, doc.workflow_state), (2, "Revision Requested"))
				self.assertTrue(doc.has_permission("amend"))

	def test_submit_and_cancel_only_through_the_workflow(self):
		user = _user("Sales Engineer")
		doc, _manager = self._quotation(user)
		doc.insert(ignore_permissions=True)
		frappe.db.set_value("Quotation", doc.name, "owner", user)
		with patch.object(workflow_guard, "called_by_user", return_value=True):
			self.assertRaises(frappe.ValidationError, frappe.get_doc("Quotation", doc.name).submit)
			frappe.db.set_value("Quotation", doc.name, "workflow_state", "Approved")
			sent = apply_workflow(frappe.get_doc("Quotation", doc.name), "Send to Client")  # the step itself passes
			accepted = apply_workflow(sent, "Client Accepted")
			self.assertRaises(frappe.ValidationError, frappe.get_doc("Quotation", accepted.name).cancel)

	def test_purchase_order_steps(self):
		"""Operations, Finance and the Managing Director can take their steps; nobody submits around them."""
		approvers = {"Operations Manager": "Operations Manager Approver", "Finance Manager": "Accounts Manager", "Managing Director": "Managing Director Approver"}
		for designation, role in approvers.items():
			user = _user(designation)
			self.assertIn(role, frappe.get_roles(user))
			for right in ("read", "write", "submit"):
				self.assertTrue(frappe.has_permission("Purchase Order", right, user=user), f"{designation} {right}")
		order = frappe._dict(doctype="Purchase Order", name="TEST-RN-PO", docstatus=1, workflow_state="Approved")
		saved = frappe.new_doc("Purchase Order").update({"workflow_state": "Draft"})
		saved.name = "TEST-RN-PO"
		saved.set("__islocal", 0)
		with patch.object(workflow_guard, "called_by_user", return_value=True), patch.object(frappe, "get_doc", return_value=saved), patch(
			"frappe.model.workflow.get_transitions", return_value=[{"next_state": "Pending Operations Approval"}]
		):
			self.assertRaises(frappe.ValidationError, workflow_guard.check, order)
