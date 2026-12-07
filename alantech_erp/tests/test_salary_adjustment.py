# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Salary Adjustment from an approved Increase recommendation, within the grade band
(alantech/doctype/salary_adjustment, ClickUp 14yr2e58rx8).

Covered: only from a finalised appraisal recommending Increase, one per appraisal; current base
from the Salary Structure Assignment; band from Employee Grade (proposal above / below refused, no
upper limit when the maximum is 0); not an increase refused; who sees it (HR, the reporting manager;
not the employee or others); workflow: the manager sends to HR, HR Manager approves / rejects, no
submit around it; approval creates a submitted Salary Structure Assignment on the effective date
with the new base (same structure); cancelling cancels it; "Create > Salary Adjustment" mapping.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_salary_adjustment

Uses the set-up of test_year_end_appraisal. Nothing is kept: each test runs in a savepoint rolled back.
"""

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import UnitTestCase
from frappe.utils import getdate

from alantech_erp.alantech.doctype.salary_adjustment import salary_adjustment as sa
from alantech_erp.tests.test_year_end_appraisal import YearEndCase

NOT_ALLOWED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestSalaryAdjustment(UnitTestCase):
	def test_hooks(self):
		self.assertIn(f"{sa.__name__}.has_permission", frappe.get_hooks("has_permission")["Salary Adjustment"])
		self.assertIn(f"{sa.__name__}.execute", frappe.get_hooks("after_migrate"))


class IntegrationTestSalaryAdjustment(YearEndCase):
	needs_salary_assignment = True

	def setUp(self):
		super().setUp()
		self.band_min, self.band_max = frappe.db.get_value("Employee Grade", self.grade, ["alt_min_gross", "alt_max_gross"])
		self.current = sa.current_assignment(self.emp.name, self.cycle.end_date)
		self.current_base = self.band_min + 1000
		frappe.db.set_value("Salary Structure Assignment", self.current.name, "base", self.current_base)

		# a final appraisal recommending Increase
		self.to_manager_review()
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")
		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Increase")
		self.act(self.mgr_user, "Send to HR")
		self.act(self.hr_user, "Finalise")

	def adjustment(self, proposed=None, user=None):
		frappe.set_user(user or self.mgr_user)
		try:
			doc = frappe.get_doc({"doctype": "Salary Adjustment", "appraisal": self.appraisal.name,
				"proposed_base": proposed or self.band_max})
			return doc.insert()
		finally:
			frappe.set_user("Administrator")

	def act_on(self, user, doc, action):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc("Salary Adjustment", doc.name), action)
		finally:
			frappe.set_user("Administrator")

	# --- proposal --------------------------------------------------------------------------------

	def test_manager_proposes_within_band(self):
		doc = self.adjustment(self.band_max)
		self.assertEqual((doc.employee, doc.grade, getdate(doc.effective_date)), (self.emp.name, self.grade, getdate(self.cycle.end_date)))
		self.assertEqual((doc.current_base, doc.current_assignment), (self.current_base, self.current.name))
		self.assertEqual((doc.band_min, doc.band_max), (self.band_min, self.band_max))
		self.assertEqual(doc.increase_amount, self.band_max - self.current_base)
		self.assertEqual((doc.workflow_state, doc.approver), ("Draft", self.mgr_user))

	def test_outside_band_refused(self):
		with self.assertRaisesRegex(sa.OutsideBandError, "outside the band"):
			self.adjustment(self.band_max + 1)
		with self.assertRaisesRegex(sa.OutsideBandError, "outside the band"):
			self.adjustment(self.band_min - 1)
		with self.assertRaisesRegex(sa.SalaryAdjustmentError, "must be more than the Current Base"):
			self.adjustment(self.current_base)
		# no upper limit
		frappe.db.set_value("Employee Grade", self.grade, "alt_max_gross", 0)
		self.assertTrue(self.adjustment(self.band_max * 10).name)

	def test_appraisal_rules(self):
		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Retain")
		with self.assertRaisesRegex(sa.SalaryAdjustmentError, "not a finalised appraisal recommending"):
			self.adjustment()
		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Increase")
		self.adjustment()
		with self.assertRaisesRegex(sa.SalaryAdjustmentError, "already has salary adjustment"):
			self.adjustment(user="Administrator")

	def test_mapping_from_appraisal(self):
		frappe.set_user(self.mgr_user)
		doc = sa.make_from_appraisal(self.appraisal.name)
		frappe.set_user("Administrator")
		self.assertTrue(doc.is_new())
		self.assertEqual((doc.employee, doc.current_base), (self.emp.name, self.current_base))

	# --- who sees it -----------------------------------------------------------------------------

	def test_visibility(self):
		doc = self.adjustment()
		for user, allowed in ((self.mgr_user, True), (self.hr_user, True), (self.emp_user, False), (self.other_user, False)):
			frappe.set_user(user)
			self.assertEqual(frappe.has_permission("Salary Adjustment", "read", doc.name), allowed, user)
			self.assertEqual(bool(frappe.get_list("Salary Adjustment", filters={"name": doc.name})), allowed, user)
		frappe.set_user(self.other_user)
		with self.assertRaises(frappe.PermissionError):
			sa.make_from_appraisal(self.appraisal.name)

	# --- workflow --------------------------------------------------------------------------------

	def test_hr_approval_creates_assignment(self):
		doc = self.adjustment(self.band_max)
		self.act_on(self.mgr_user, doc, "Send to HR")
		with self.assertRaises(NOT_ALLOWED):
			self.act_on(self.mgr_user, doc, "Approve")
		frappe.set_user(self.hr_user)
		with self.assertRaisesRegex(sa.SalaryAdjustmentError, "approved only with Approve"):
			frappe.get_doc("Salary Adjustment", doc.name).submit()
		frappe.set_user("Administrator")

		approved = self.act_on(self.hr_user, doc, "Approve")
		self.assertEqual((approved.workflow_state, approved.docstatus), ("Approved", 1))
		new = frappe.get_doc("Salary Structure Assignment", approved.salary_structure_assignment)
		self.assertEqual((new.employee, new.docstatus, new.base), (self.emp.name, 1, self.band_max))
		self.assertEqual(getdate(new.from_date), getdate(self.cycle.end_date))
		self.assertEqual(new.salary_structure, frappe.db.get_value("Salary Structure Assignment", self.current.name, "salary_structure"))
		self.assertEqual(sa.current_assignment(self.emp.name, self.cycle.end_date).name, new.name)

		self.act_on(self.hr_user, doc, "Cancel")
		self.assertEqual(frappe.db.get_value("Salary Structure Assignment", new.name, "docstatus"), 2)

	def test_reject_and_resend(self):
		doc = self.adjustment()
		self.act_on(self.mgr_user, doc, "Send to HR")
		self.assertEqual(self.act_on(self.hr_user, doc, "Reject").workflow_state, "Rejected")
		frappe.set_user(self.mgr_user)
		edited = frappe.get_doc("Salary Adjustment", doc.name)
		edited.proposed_base = self.band_max - 500
		edited.save()
		frappe.set_user("Administrator")
		self.assertEqual(self.act_on(self.mgr_user, doc, "Send to HR").workflow_state, "HR Approval")
