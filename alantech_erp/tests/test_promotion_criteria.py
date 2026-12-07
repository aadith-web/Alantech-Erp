# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Promotion criteria on the Employee Promotion (setup/promotion_criteria.py,
alantech/doctype/promotion_criteria, ClickUp 14yr2e58rxa).

Covered: criteria checks (level 0-5, training once); an eligible employee (Promote recommended,
rating, competence score, years in grade, training done via the Skill Map or attendance) gets the
promotion saved and submitted, with the inputs shown; each unmet criterion refuses it, all listed;
an appraisal picked by HR must be the employee's finalised one; disabled / no criteria: not checked;
"Create Promotion" from the appraisal links it; the form's Check Criteria call.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_promotion_criteria

Uses the set-up of test_year_end_appraisal. Nothing is kept: each test runs in a savepoint rolled back.
"""

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import add_days, today

from alantech_erp.setup import promotion_criteria as pc
from alantech_erp.setup.appraisal_promotion import make_promotion
from alantech_erp.tests.test_year_end_appraisal import YearEndCase


class UnitTestPromotionCriteria(UnitTestCase):
	def test_hooks(self):
		self.assertIn("alantech_erp.setup.promotion_criteria.validate", frappe.get_hooks("doc_events")["Employee Promotion"]["validate"])
		self.assertIn("alantech_erp.setup.promotion_criteria.execute", frappe.get_hooks("after_migrate"))


class IntegrationTestPromotionCriteria(YearEndCase):
	def setUp(self):
		super().setUp()
		pc.execute()
		# final appraisal: Exceeds Expectations, Competence Score 5, recommending Promote
		self.to_hr_review()
		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Promote")
		self.act(self.hr_user, "Finalise")

		self.program = frappe.get_doc({
			"doctype": "Training Program",
			"training_program": f"_Test Leadership {frappe.generate_hash(length=5)}",
			"company": self.emp.company,
			"description": "Leadership basics",
		}).insert(ignore_permissions=True).name
		self.event = frappe.get_doc({
			"doctype": "Training Event",
			"event_name": f"_Test Leadership Day {frappe.generate_hash(length=5)}",
			"training_program": self.program,
			"event_status": "Completed",
			"type": "Workshop",
			"company": self.emp.company,
			"location": "Head Office",
			"start_time": f"{add_days(today(), -30)} 09:00:00",
			"end_time": f"{add_days(today(), -30)} 17:00:00",
			"introduction": "Leadership",
		}).insert(ignore_permissions=True)
		self.event.submit()

		self.years = pc.years_in_grade(self.emp.name, self.grade, today())
		frappe.db.delete("Promotion Criteria", {"grade": self.grade})
		self.criteria = frappe.get_doc({
			"doctype": "Promotion Criteria",
			"grade": self.grade,
			"minimum_rating": "Meets Expectations",
			"minimum_competence_level": 4,
			"minimum_years_in_grade": max(self.years - 0.5, 0),
			"required_trainings": [{"training_program": self.program}],
		}).insert(ignore_permissions=True)

	def trained(self):
		skill_map = frappe.get_doc({"doctype": "Employee Skill Map", "employee": self.emp.name}) \
			if not frappe.db.exists("Employee Skill Map", self.emp.name) else frappe.get_doc("Employee Skill Map", self.emp.name)
		skill_map.append("trainings", {"training": self.event.name, "training_date": add_days(today(), -30)})
		skill_map.save(ignore_permissions=True)

	def promotion(self, **changes):
		doc = frappe.get_doc({
			"doctype": "Employee Promotion",
			"employee": self.emp.name,
			"promotion_date": today(),
			"company": self.emp.company,
		})
		doc.update(changes)
		return doc

	def set_criteria(self, **values):
		frappe.db.set_value("Promotion Criteria", self.criteria.name, values)
		frappe.clear_document_cache("Promotion Criteria", self.criteria.name)

	# --- criteria master -------------------------------------------------------------------------

	def test_criteria_checks(self):
		doc = frappe.get_doc("Promotion Criteria", self.criteria.name)
		doc.minimum_competence_level = 6
		with self.assertRaisesRegex(frappe.ValidationError, "from 0 to 5"):
			doc.save()
		doc.reload()
		doc.append("required_trainings", {"training_program": self.program})
		with self.assertRaisesRegex(frappe.ValidationError, "listed more than once"):
			doc.save()

	# --- eligible --------------------------------------------------------------------------------

	def test_eligible_employee_promoted(self):
		self.trained()
		doc = self.promotion().insert(ignore_permissions=True)
		self.assertEqual(
			(doc.alt_appraisal, doc.alt_promotion_criteria, doc.alt_criteria_status, doc.alt_appraisal_rating, doc.alt_competence_score),
			(self.appraisal.name, self.grade, "Met", "Exceeds Expectations", 5),
		)
		self.assertEqual(doc.alt_years_in_grade, self.years)
		self.assertEqual(doc.alt_trainings_done, self.program)
		doc.submit()
		self.assertEqual(doc.docstatus, 1)

	def test_training_done_by_attendance(self):
		self.event.append("employees", {"employee": self.emp.name, "status": "Completed"})
		self.event.save(ignore_permissions=True)
		self.assertEqual(self.promotion().insert(ignore_permissions=True).alt_criteria_status, "Met")

	# --- not eligible ----------------------------------------------------------------------------

	def test_every_unmet_criterion_listed(self):
		self.set_criteria(minimum_rating="Outstanding", minimum_competence_level=5, minimum_years_in_grade=self.years + 1)
		frappe.db.set_value("Appraisal", self.appraisal.name, {"alt_recommendation": "Retain", "alt_competence_score": 3.5})
		with self.assertRaises(pc.PromotionCriteriaError) as raised:
			self.promotion().insert(ignore_permissions=True)
		message = str(raised.exception)
		for part in ("does not recommend Promote", "Overall Rating Exceeds Expectations is below Outstanding",
				"Competence Score 3.5 is below 5", "years in grade", "training not done"):
			self.assertIn(part, message)

	def test_each_criterion(self):
		self.trained()
		cases = [
			({"minimum_rating": "Outstanding"}, "below Outstanding"),
			({"minimum_competence_level": 5}, None),  # the score is 5: exactly the minimum is enough
			({"minimum_years_in_grade": self.years + 1}, "years in grade"),
		]
		for values, message in cases:
			before = {k: self.criteria.get(k) for k in values}
			self.set_criteria(**values)
			if message:
				with self.assertRaisesRegex(pc.PromotionCriteriaError, message):
					self.promotion().insert(ignore_permissions=True)
			else:
				self.assertEqual(self.promotion().insert(ignore_permissions=True).alt_criteria_status, "Met")
				frappe.db.delete("Employee Promotion", {"employee": self.emp.name, "docstatus": 0})
			self.set_criteria(**before)

		frappe.db.set_value("Appraisal", self.appraisal.name, "alt_recommendation", "Increase")
		with self.assertRaisesRegex(pc.PromotionCriteriaError, "does not recommend Promote"):
			self.promotion().insert(ignore_permissions=True)
		self.set_criteria(require_recommendation=0)
		self.assertEqual(self.promotion().insert(ignore_permissions=True).alt_criteria_status, "Met")

	def test_no_appraisal(self):
		self.trained()
		frappe.db.set_value("Appraisal", self.appraisal.name, "docstatus", 2)
		with self.assertRaisesRegex(pc.PromotionCriteriaError, "no finalised appraisal"):
			self.promotion().insert(ignore_permissions=True)

	def test_picked_appraisal_must_be_final_and_own(self):
		self.trained()
		other = frappe.get_all("Appraisal", filters={"employee": ("!=", self.emp.name)}, pluck="name", limit=1)
		if other:
			with self.assertRaisesRegex(pc.PromotionCriteriaError, "is not a finalised appraisal of"):
				self.promotion(alt_appraisal=other[0]).insert(ignore_permissions=True)

	def test_without_criteria_not_checked(self):
		self.set_criteria(enabled=0)
		doc = self.promotion().insert(ignore_permissions=True)  # no training, but not checked
		self.assertEqual((doc.alt_promotion_criteria, doc.alt_criteria_status), (None, f"No criteria for grade {self.grade}"))

	# --- from the appraisal, form check ----------------------------------------------------------

	def test_create_from_appraisal_and_check(self):
		self.trained()
		frappe.set_user(self.hr_user)
		doc = make_promotion(self.appraisal.name)
		frappe.set_user("Administrator")
		self.assertEqual(doc.alt_appraisal, self.appraisal.name)
		doc.promotion_date = today()
		result = pc.check(doc.as_json())
		self.assertEqual((result["unmet"], result["values"]["alt_criteria_status"]), ([], "Met"))

		self.set_criteria(minimum_rating="Outstanding")
		self.assertEqual(len(pc.check(doc.as_json())["unmet"]), 1)
