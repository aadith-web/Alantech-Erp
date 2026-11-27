# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Appraisal: self appraisal by the appraisee only; KRAs and feedback by HR or the reporting manager
(setup/appraisal_access.py).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_appraisal_access

Unit: hooks and form script wired. Integration, with an Appraisal of the site that has self ratings
and goals (skipped when there is none): the rules are checked as the appraisee, the reporting manager,
another employee and an HR user. Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from alantech_erp.setup import appraisal_access
from alantech_erp.setup.appraisal_access import get_access


class UnitTestHooks(UnitTestCase):
	def test_hooks(self):
		events = frappe.get_hooks("doc_events")
		self.assertIn("alantech_erp.setup.appraisal_access.validate", events["Appraisal"]["before_validate"])
		self.assertIn(
			"alantech_erp.setup.appraisal_access.validate_feedback",
			events["Employee Performance Feedback"]["validate"],
		)

	def test_self_appraisal_ignores_unrated_rows(self):
		doc = frappe._dict(self_ratings=[frappe._dict(criteria="A", rating=0)], reflections=" ")
		self.assertEqual(appraisal_access.self_appraisal(doc), ({}, ""))


class IntegrationTestAppraisalAccess(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		names = [
			n
			for n in frappe.get_all("Appraisal", pluck="name", order_by="creation")
			if frappe.db.exists("Employee Feedback Rating", {"parent": n, "parentfield": "self_ratings"})
			and frappe.db.exists("Appraisal Goal", {"parent": n})
		]
		if not names:
			raise cls.skipTest(cls, "Need an Appraisal with self ratings and goals")
		cls.appraisal_name = names[0]

	def setUp(self):
		from alantech_erp.alantech.doctype.document.test_document import make_user

		frappe.set_user("Administrator")
		frappe.db.savepoint("appraisal_access")
		self.addCleanup(frappe.db.rollback, save_point="appraisal_access")
		self.addCleanup(frappe.set_user, "Administrator")

		self.before = frappe.get_doc("Appraisal", self.appraisal_name)
		employees = frappe.get_all(
			"Employee",
			filters={"status": "Active", "name": ("!=", self.before.employee)},
			pluck="name",
			order_by="creation",
			limit=2,
		)
		if len(employees) < 2:
			self.skipTest("Need two more active employees")
		manager, other = employees
		frappe.db.set_value("Employee", self.before.employee, "reports_to", manager)
		self.appraisee = make_user("_test-apr-self@example.com", ["Employee"], self.before.employee)
		self.manager = make_user("_test-apr-manager@example.com", ["Employee"], manager)
		self.other = make_user("_test-apr-other@example.com", ["Employee"], other)
		self.hr = make_user("_test-apr-hr@example.com", ["HR User", "HR Manager"])

	def edited(self, changes):
		"""A copy of the appraisal with `changes`; "table__field" edits the first row of a table."""
		doc = frappe.get_doc(self.before.as_dict())
		doc._doc_before_save = self.before
		for key, value in changes.items():
			if "__" in key:
				table, field = key.split("__")
				doc.get(table)[0].set(field, value)
			else:
				doc.set(key, value)
		return doc

	def check(self, user, allowed, **changes):
		frappe.set_user(user)
		doc = self.edited(changes)
		if allowed:
			appraisal_access.validate(doc)
		else:
			with self.assertRaises(frappe.PermissionError):
				appraisal_access.validate(doc)

	def test_self_appraisal_only_by_appraisee(self):
		self.check(self.appraisee, True, self_ratings__rating=0.8, reflections="Met my targets")
		for user in (self.hr, self.manager, self.other):
			self.check(user, False, self_ratings__rating=0.8)
			self.check(user, False, reflections="Written by someone else")

	def test_kras_read_only_for_basic_employee(self):
		goal = self.before.goals[0]
		score, weightage = (goal.score or 0) + 1, (goal.per_weightage or 0) + 1
		for user in (self.appraisee, self.other):
			self.check(user, False, goals__score=score)
			self.check(user, False, goals__per_weightage=weightage)
			self.check(user, False, remarks="Changed")
		for user in (self.hr, self.manager):
			self.check(user, True, goals__score=score, remarks="Reviewed")

	def test_unchanged_save_allowed_for_everyone(self):
		for user in (self.appraisee, self.manager, self.other, self.hr):
			self.check(user, True)

	def test_new_appraisal_by_hr_without_self_ratings(self):
		frappe.set_user(self.hr)
		doc = frappe.get_doc(self.before.as_dict())
		doc.name = None
		doc.__islocal = 1
		for row in doc.self_ratings:
			row.rating = 0
		doc.reflections = ""
		appraisal_access.validate(doc)
		doc.self_ratings[0].rating = 0.6
		with self.assertRaises(frappe.PermissionError):
			appraisal_access.validate(doc)

	def test_form_access_flags(self):
		employee = self.before.employee
		expected = {
			self.appraisee: (False, False, True),
			self.other: (False, False, False),
			self.manager: (True, True, False),
			self.hr: (True, True, False),
		}
		for user, (kras, feedback, self_appraise) in expected.items():
			frappe.set_user(user)
			access = get_access(employee)
			self.assertEqual(
				(access["can_edit_kras"], access["can_give_feedback"], access["can_self_appraise"]),
				(kras, feedback, self_appraise),
				user,
			)

	def test_feedback_only_by_hr_or_manager(self):
		feedback = frappe._dict(employee=self.before.employee)
		for user in (self.appraisee, self.other):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				appraisal_access.validate_feedback(feedback)
		for user in (self.manager, self.hr):
			frappe.set_user(user)
			appraisal_access.validate_feedback(feedback)
