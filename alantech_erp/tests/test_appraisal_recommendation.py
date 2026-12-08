# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Appraisal recommendation and effective date (setup/appraisal_recommendation.py, ClickUp 14yr2e58rx7).

Covered: the list and the outcome each recommendation triggers; who may set it and when (the
reporting manager / HR in Manager Review / HR Review; not the appraisee, not in Self Appraisal);
Recommendation and Effective Date required to Send to HR and to Finalise; effective date not before
the appraisal start; HR approval recorded by Finalise, after which the recommendation is fixed and
`approved_recommendation` returns it; fields in the app's fixtures.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_appraisal_recommendation

Uses the set-up of test_year_end_appraisal. Nothing is kept: each test runs in a savepoint rolled back.
"""

import json

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import add_days, getdate

from alantech_erp.setup import appraisal_recommendation as rec
from alantech_erp.tests.test_year_end_appraisal import YearEndCase


class UnitTestRecommendation(UnitTestCase):
	def test_list_and_outcomes(self):
		self.assertEqual(
			rec.RECOMMENDATIONS, ("Promote", "Increase", "Merit Bonus", "Retain", "Develop", "Performance Plan")
		)
		self.assertEqual(rec.OUTCOMES, {
			"Increase": "Salary Adjustment", "Merit Bonus": "Merit Bonus", "Promote": "Employee Promotion",
		})

	def test_in_fixtures(self):
		path = frappe.get_app_path("alantech_erp", "fixtures", "custom_field.json")
		names = {d["name"] for d in json.load(open(path))}
		for field in ("alt_recommendation", "alt_recommendation_effective_date", "alt_recommendation_remarks"):
			self.assertIn(f"Appraisal-{field}", names)

	def test_hooks(self):
		self.assertIn(
			"alantech_erp.setup.appraisal_recommendation.validate",
			frappe.get_hooks("doc_events")["Appraisal"]["validate"],
		)


class IntegrationTestRecommendation(YearEndCase):
	def set_recommendation(self, user, recommendation, date=None, **extra):
		frappe.set_user(user)
		try:
			doc = frappe.get_doc("Appraisal", self.appraisal.name)
			doc.alt_recommendation = recommendation
			doc.alt_recommendation_effective_date = date
			doc.update(extra)
			doc.save()
			return doc
		finally:
			frappe.set_user("Administrator")

	def rate_without_recommendation(self):
		self.to_manager_review()
		self.edit(self.mgr_user, [4, 3, 5], "manager_rating")  # also recommends Retain
		self.set_recommendation(self.mgr_user, None)

	def test_manager_sets_recommendation(self):
		self.to_manager_review()
		doc = self.set_recommendation(self.mgr_user, "Increase", self.cycle.end_date, alt_recommendation_remarks="Strong year")
		self.assertEqual(doc.alt_recommendation_outcome, "Salary Adjustment")
		doc = self.set_recommendation(self.mgr_user, "Develop", self.cycle.end_date)
		self.assertEqual(doc.alt_recommendation_outcome, "None")

	def test_who_and_when(self):
		# nobody in Self Appraisal, not even HR; the manager cannot open it yet (shared at Manager Review)
		for user in (self.emp_user, self.hr_user):
			with self.assertRaisesRegex(frappe.PermissionError, "set by the reporting manager or HR"):
				self.set_recommendation(user, "Promote", self.cycle.end_date)
		with self.assertRaises(frappe.PermissionError):
			self.set_recommendation(self.mgr_user, "Promote", self.cycle.end_date)
		self.to_manager_review()
		with self.assertRaisesRegex(frappe.PermissionError, "set by the reporting manager or HR"):
			self.set_recommendation(self.emp_user, "Promote", self.cycle.end_date)  # the appraisee
		self.set_recommendation(self.mgr_user, "Promote", self.cycle.end_date)

	def test_required_to_send_to_hr(self):
		self.rate_without_recommendation()
		with self.assertRaisesRegex(rec.RecommendationError, "Fill in .*Recommendation"):
			self.act(self.mgr_user, "Send to HR")
		self.set_recommendation(self.mgr_user, "Merit Bonus")
		with self.assertRaisesRegex(rec.RecommendationError, "Recommendation Effective Date"):
			self.act(self.mgr_user, "Send to HR")
		self.set_recommendation(self.mgr_user, "Merit Bonus", self.cycle.end_date)
		self.assertEqual(self.act(self.mgr_user, "Send to HR").workflow_state, "HR Review")

	def test_effective_date_not_before_start(self):
		self.to_manager_review()
		with self.assertRaisesRegex(rec.RecommendationError, "cannot be before the appraisal start date"):
			self.set_recommendation(self.mgr_user, "Increase", add_days(self.cycle.start_date, -1))

	def test_hr_approval_recorded(self):
		self.to_hr_review()  # manager recommended Retain
		self.assertIsNone(rec.approved_recommendation(self.appraisal.name))

		# HR may change it in HR Review, but not clear it before finalising
		self.set_recommendation(self.hr_user, "Promote", self.cycle.end_date)
		self.set_recommendation(self.hr_user, None)
		with self.assertRaisesRegex(rec.RecommendationError, "Fill in"):
			self.act(self.hr_user, "Finalise")
		self.set_recommendation(self.hr_user, "Promote", self.cycle.end_date)

		final = self.act(self.hr_user, "Finalise")
		self.assertEqual((final.docstatus, final.alt_hr_reviewed_by), (1, self.hr_user))
		self.assertEqual(rec.approved_recommendation(self.appraisal.name), ("Promote", getdate(self.cycle.end_date)))
		with self.assertRaises(frappe.ValidationError):
			self.set_recommendation(self.hr_user, "Increase", self.cycle.end_date)  # final: fixed
