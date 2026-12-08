# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Competence library and competence objectives per grade (ClickUp 14yr2e58rx4):
alantech/doctype/competence, setup/appraisal_competence.py.

Covered: library rules (grade once, level 1-5) and permissions (HR Manager edits, HR User /
Employee read); the picker lists only enabled competences of the employee's grade (none without a
grade; the reporting manager may use it, another employee may not); on the Appraisal: Expected
Level from the library, weights total 100%, Target Score 1-5, competence of another grade /
disabled / twice refused, an employee without a grade refused; the appraisee saves their
objectives, another employee may not change them.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_appraisal_competence

Integration tests use a Draft Appraisal of the site whose employee has a Grade (skipped when there
is none). Nothing is kept: each test runs in a savepoint rolled back after it.
"""

import frappe
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase, UnitTestCase

from alantech_erp.setup import appraisal_competence as ac
from alantech_erp.tests.test_employee_notice_period import make_user


class UnitTestHooks(UnitTestCase):
	def test_hooks(self):
		self.assertIn(
			"alantech_erp.setup.appraisal_competence.validate", frappe.get_hooks("doc_events")["Appraisal"]["validate"]
		)
		self.assertIn("alantech_erp.setup.appraisal_competence.execute", frappe.get_hooks("after_migrate"))


class IntegrationTestCompetence(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		rows = frappe.db.sql(
			"""select a.name, a.employee, e.grade from tabAppraisal a join tabEmployee e on e.name = a.employee
			where a.docstatus = 0 and ifnull(e.grade, '') != '' order by a.creation limit 1""",
			as_dict=True,
		)
		if not rows:
			raise cls.skipTest(cls, "Need a Draft Appraisal of an employee with a Grade")
		cls.appraisal, cls.employee, cls.grade = rows[0].name, rows[0].employee, rows[0].grade
		cls.other_grade = frappe.db.get_value("Employee Grade", {"name": ("!=", cls.grade)}, "name")

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("competence_test")
		self.addCleanup(frappe.db.rollback, save_point="competence_test")
		self.addCleanup(frappe.set_user, "Administrator")
		ac.execute()

		self.communication = self.competence("_Test Communication", [(self.grade, 3), (self.other_grade, 4)])
		self.teamwork = self.competence("_Test Teamwork", [(self.grade, 2)])
		self.leadership = self.competence("_Test Leadership", [(self.other_grade, 4)])  # not for our grade

		manager, other = frappe.get_all(
			"Employee", filters={"status": "Active", "name": ("!=", self.employee)}, pluck="name", limit=2
		)
		frappe.db.set_value("Employee", self.employee, "reports_to", manager)
		self.appraisee = make_user("_test-comp-self@example.com", ["Employee"], self.employee)
		self.manager = make_user("_test-comp-mgr@example.com", ["Employee"], manager)
		self.other = make_user("_test-comp-other@example.com", ["Employee"], other)
		for employee, user in ((self.employee, self.appraisee), (manager, self.manager), (other, self.other)):
			add_user_permission("Employee", employee, user, ignore_permissions=True)

	def competence(self, name, levels, **changes):
		doc = frappe.get_doc({
			"doctype": "Competence",
			"competence_name": name,
			"description": f"{name} skills",
			"grade_levels": [{"grade": g, "expected_level": lvl} for g, lvl in levels],
		})
		doc.update(changes)
		return doc.insert(ignore_permissions=True).name

	def appraisal_with(self, rows):
		doc = frappe.get_doc("Appraisal", self.appraisal)
		doc.set(ac.TABLE, [{"competence": c, "target_score": t, "weight": w} for c, t, w in rows])
		return doc

	def query(self, txt=""):
		return ac.competence_query("Competence", txt, "name", 0, 20, {"employee": self.employee})

	# --- library ---------------------------------------------------------------------------------

	def test_library_rules(self):
		with self.assertRaisesRegex(frappe.ValidationError, "listed more than once"):
			self.competence("_Test Dup", [(self.grade, 2), (self.grade, 3)])
		for level in (0, 6):
			with self.assertRaisesRegex(frappe.ValidationError, "Expected Level must be from 1 to 5"):
				self.competence(f"_Test Level {level}", [(self.grade, level)])

	def test_library_permissions(self):
		for user in (self.appraisee, make_user("_test-comp-hru@example.com", ["HR User"])):
			frappe.set_user(user)
			self.assertTrue(frappe.has_permission("Competence", "read", self.teamwork))
			self.assertFalse(frappe.has_permission("Competence", "write", self.teamwork))
			self.assertFalse(frappe.has_permission("Competence", "create"))
		frappe.set_user(make_user("_test-comp-hrm@example.com", ["HR Manager"]))
		self.assertTrue(frappe.has_permission("Competence", "create"))

	# --- picker ----------------------------------------------------------------------------------

	def test_picker_lists_only_the_grade(self):
		frappe.db.set_value("Competence", self.teamwork, "enabled", 0)
		frappe.set_user(self.appraisee)
		self.assertEqual([r[0] for r in self.query("_Test")], [self.communication])
		self.assertEqual(self.query("_Test")[0][1], 3)  # expected level shown

		frappe.set_user(self.manager)
		self.assertEqual([r[0] for r in self.query("_Test")], [self.communication])

		frappe.set_user(self.other)
		with self.assertRaises(frappe.PermissionError):
			self.query()

		frappe.set_user("Administrator")
		frappe.db.set_value("Employee", self.employee, "grade", None)
		self.assertEqual(self.query(), [])

	# --- appraisal rows --------------------------------------------------------------------------

	def test_objectives_saved_with_weight_and_target(self):
		frappe.set_user(self.appraisee)
		doc = self.appraisal_with([(self.communication, 4, 60), (self.teamwork, 3, 40)])
		doc.save()
		frappe.set_user("Administrator")
		rows = frappe.get_all(
			"Appraisal Competence", filters={"parent": self.appraisal},
			fields=["competence", "expected_level", "target_score", "weight"], order_by="idx",
		)
		self.assertEqual(
			[(r.competence, r.expected_level, r.target_score, r.weight) for r in rows],
			[(self.communication, 3, 4, 60), (self.teamwork, 2, 3, 40)],
		)
		self.assertEqual(frappe.db.get_value("Appraisal", self.appraisal, "alt_employee_grade"), self.grade)

	def test_weights_total_100(self):
		with self.assertRaisesRegex(ac.CompetenceObjectiveError, "add up to 90.0%"):
			self.appraisal_with([(self.communication, 4, 60), (self.teamwork, 3, 30)]).save()
		with self.assertRaisesRegex(ac.CompetenceObjectiveError, "must be more than 0"):
			self.appraisal_with([(self.communication, 4, 100), (self.teamwork, 3, 0)]).save()

	def test_row_rules(self):
		cases = [
			([(self.leadership, 4, 100)], "is not a competence for grade"),
			([(self.communication, 4, 50), (self.communication, 3, 50)], "listed more than once"),
			([(self.communication, 6, 100)], "Target Score must be from 1 to 5"),
			([(self.communication, 0, 100)], "Target Score must be from 1 to 5"),
		]
		for rows, message in cases:
			with self.assertRaisesRegex(ac.CompetenceObjectiveError, message):
				self.appraisal_with(rows).save()

		frappe.db.set_value("Competence", self.communication, "enabled", 0)
		with self.assertRaisesRegex(ac.CompetenceObjectiveError, "is not a competence for grade"):
			self.appraisal_with([(self.communication, 4, 100)]).save()

	def test_employee_without_grade(self):
		frappe.db.set_value("Employee", self.employee, "grade", None)
		with self.assertRaisesRegex(ac.CompetenceObjectiveError, "Set the Grade on employee"):
			self.appraisal_with([(self.communication, 4, 100)]).save()
		self.appraisal_with([]).save()  # no rows: nothing to check

	def test_who_may_change(self):
		doc = self.appraisal_with([(self.communication, 4, 100)])
		doc._doc_before_save = frappe.get_doc("Appraisal", self.appraisal)
		for user in (self.appraisee, self.manager):
			frappe.set_user(user)
			ac.validate_access(doc)  # allowed
		frappe.set_user(self.other)
		with self.assertRaisesRegex(frappe.PermissionError, "can change the competence objectives"):
			ac.validate_access(doc)
