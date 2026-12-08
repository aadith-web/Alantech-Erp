# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Promotion criteria on the Employee Promotion (ClickUp 14yr2e58rxa, parent 14yr2e58rx1).

When an enabled Promotion Criteria exists for the employee's current Grade, the Employee Promotion is
checked on every save (and so on submit) and refused unless every criterion is met:
    Recommendation   the appraisal recommends Promote (when the criteria require it)
    Rating           the appraisal's Overall Rating is at least the Minimum Rating
    Competence       the appraisal's Competence Score (manager ratings, 1-5) is at least the minimum
    Years in grade   from the start in the grade to the Promotion Date: the last submitted promotion
                     into the grade (alt_grade), else the first submitted Salary Structure Assignment
                     in it, else the date of joining
    Training         each required Training Program done: a Training Event of the program in the
                     employee's Employee Skill Map (Employee Training), or attended with status
                     Completed / Feedback Submitted
The appraisal: the one HR picks in "Appraisal" (a finalised appraisal of the employee), else the
latest finalised one (latest cycle). The inputs found are shown in the Promotion Criteria section
(read only) with the result. Without criteria for the grade nothing is checked.

Then HRMS's Employee Promotion applies the designation (Promotion Details) and setup/promotion_grade.py
the salary (Amount -> Revised CTC) on submit, as before.

Hooks: Employee Promotion validate -> validate; after_migrate -> execute (custom fields).
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, date_diff, flt, getdate

from alantech_erp.alantech.doctype.merit_bonus_rule.merit_bonus_rule import meets

DOCTYPE = "Employee Promotion"
DONE_STATUSES = ("Completed", "Feedback Submitted")

CUSTOM_FIELDS = {
	DOCTYPE: [
		{"fieldname": "alt_criteria_section", "label": "Promotion Criteria", "fieldtype": "Section Break",
		 "insert_after": "promotion_details", "collapsible": 0},
		{"fieldname": "alt_appraisal", "label": "Appraisal", "fieldtype": "Link", "options": "Appraisal",
		 "insert_after": "alt_criteria_section",
		 "description": "Finalised appraisal the criteria are checked against; empty: the latest one"},
		{"fieldname": "alt_promotion_criteria", "label": "Criteria", "fieldtype": "Link", "options": "Promotion Criteria",
		 "read_only": 1, "insert_after": "alt_appraisal"},
		{"fieldname": "alt_criteria_status", "label": "Result", "fieldtype": "Data", "read_only": 1, "insert_after": "alt_promotion_criteria"},
		{"fieldname": "alt_criteria_column", "fieldtype": "Column Break", "insert_after": "alt_criteria_status"},
		{"fieldname": "alt_appraisal_rating", "label": "Overall Rating", "fieldtype": "Data", "read_only": 1, "insert_after": "alt_criteria_column"},
		{"fieldname": "alt_competence_score", "label": "Competence Score", "fieldtype": "Float", "read_only": 1,
		 "insert_after": "alt_appraisal_rating"},
		{"fieldname": "alt_years_in_grade", "label": "Years in Grade", "fieldtype": "Float", "precision": "1", "read_only": 1,
		 "insert_after": "alt_competence_score"},
		{"fieldname": "alt_trainings_done", "label": "Required Training Done", "fieldtype": "Small Text", "read_only": 1,
		 "insert_after": "alt_years_in_grade"},
	],
}

MET, NOT_MET = "Met", "Not Met"


class PromotionCriteriaError(frappe.ValidationError):
	pass


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)


# --- inputs ---------------------------------------------------------------------------------------


def latest_appraisal(employee):
	Appraisal, Cycle = frappe.qb.DocType("Appraisal"), frappe.qb.DocType("Appraisal Cycle")
	rows = (
		frappe.qb.from_(Appraisal).left_join(Cycle).on(Cycle.name == Appraisal.appraisal_cycle)
		.select(Appraisal.name)
		.where((Appraisal.employee == employee) & (Appraisal.docstatus == 1))
		.orderby(Cycle.end_date, order=frappe.qb.desc).orderby(Appraisal.creation, order=frappe.qb.desc)
		.limit(1)
	).run()
	return rows[0][0] if rows else None


def grade_start(employee, grade, exclude=None):
	promotion = frappe.get_all(
		DOCTYPE, filters={"employee": employee, "docstatus": 1, "alt_grade": grade, "name": ("!=", exclude or "")},
		pluck="promotion_date", order_by="promotion_date desc", limit=1,
	)
	if promotion:
		return getdate(promotion[0])
	assignment = frappe.get_all(
		"Salary Structure Assignment", filters={"employee": employee, "docstatus": 1, "grade": grade},
		pluck="from_date", order_by="from_date asc", limit=1,
	)
	if assignment:
		return getdate(assignment[0])
	joined = frappe.db.get_value("Employee", employee, "date_of_joining")
	return getdate(joined) if joined else None


def years_in_grade(employee, grade, on_date, exclude=None):
	start = grade_start(employee, grade, exclude)
	return flt(date_diff(on_date, start) / 365.25, 1) if start else 0


def training_done(employee, program, on_date=None):
	events = frappe.get_all("Training Event", filters={"training_program": program, "docstatus": ("!=", 2)}, pluck="name")
	if not events:
		return False
	filters = {"parenttype": "Employee Skill Map", "parent": employee, "training": ("in", events)}
	if on_date:
		filters["training_date"] = ("<=", getdate(on_date))
	if frappe.db.exists("Employee Training", filters):
		return True
	return bool(frappe.db.exists(
		"Training Event Employee",
		{"parenttype": "Training Event", "parent": ("in", events), "employee": employee, "status": ("in", DONE_STATUSES)},
	))


# --- the check ------------------------------------------------------------------------------------


def evaluate(doc):
	"""Fill the criteria section; return the unmet criteria (empty: met or no criteria)."""
	grade = frappe.db.get_value("Employee", doc.employee, "grade") if doc.employee else None
	criteria_name = grade and frappe.db.get_value("Promotion Criteria", {"grade": grade, "enabled": 1})
	doc.alt_promotion_criteria = criteria_name or None
	if not criteria_name:
		doc.alt_criteria_status = _("No criteria for grade {0}").format(grade) if grade else _("Employee has no grade")
		for field in ("alt_appraisal_rating", "alt_competence_score", "alt_years_in_grade", "alt_trainings_done"):
			doc.set(field, None)
		return []

	criteria = frappe.get_cached_doc("Promotion Criteria", criteria_name)
	unmet = []

	if doc.get("alt_appraisal"):
		values = frappe.db.get_value("Appraisal", doc.alt_appraisal, ["employee", "docstatus"], as_dict=True)
		if not values or values.employee != doc.employee or values.docstatus != 1:
			throw(_("Appraisal {0} is not a finalised appraisal of {1}.").format(
				frappe.bold(doc.alt_appraisal), frappe.bold(doc.employee_name or doc.employee)
			))
	appraisal = doc.get("alt_appraisal") or latest_appraisal(doc.employee)
	doc.alt_appraisal = appraisal
	values = frappe.db.get_value(
		"Appraisal", appraisal, ["alt_overall_rating", "alt_competence_score", "alt_recommendation"], as_dict=True
	) if appraisal else None
	doc.alt_appraisal_rating = values.alt_overall_rating if values else None
	doc.alt_competence_score = flt(values.alt_competence_score) if values else 0

	needs_appraisal = cint(criteria.require_recommendation) or criteria.minimum_rating or flt(criteria.minimum_competence_level)
	if needs_appraisal and not values:
		unmet.append(_("no finalised appraisal"))
	elif values:
		if cint(criteria.require_recommendation) and values.alt_recommendation != "Promote":
			unmet.append(_("the appraisal does not recommend Promote (it recommends {0})").format(values.alt_recommendation or _("nothing")))
		if criteria.minimum_rating and not meets(values.alt_overall_rating, criteria.minimum_rating):
			unmet.append(_("Overall Rating {0} is below {1}").format(values.alt_overall_rating or _("(none)"), criteria.minimum_rating))
		if flt(criteria.minimum_competence_level) and flt(values.alt_competence_score) < flt(criteria.minimum_competence_level):
			unmet.append(_("Competence Score {0} is below {1}").format(
				flt(values.alt_competence_score, 2), flt(criteria.minimum_competence_level, 2)
			))

	on_date = doc.promotion_date or frappe.utils.today()
	doc.alt_years_in_grade = years_in_grade(doc.employee, grade, on_date, exclude=doc.name)
	if flt(criteria.minimum_years_in_grade) and flt(doc.alt_years_in_grade) < flt(criteria.minimum_years_in_grade):
		unmet.append(_("{0} years in grade {1}, {2} needed").format(doc.alt_years_in_grade, grade, flt(criteria.minimum_years_in_grade, 1)))

	done, missing = [], []
	for row in criteria.required_trainings:
		(done if training_done(doc.employee, row.training_program, on_date) else missing).append(row.training_program)
	doc.alt_trainings_done = ", ".join(done) if criteria.required_trainings else None
	if missing:
		unmet.append(_("training not done: {0}").format(", ".join(missing)))

	doc.alt_criteria_status = MET if not unmet else NOT_MET
	return unmet


def validate(doc, method=None):
	"""Employee Promotion validate."""
	unmet = evaluate(doc)
	if unmet:
		throw(
			_("{0} does not meet the promotion criteria of grade {1}:").format(
				frappe.bold(doc.employee_name or doc.employee), frappe.bold(frappe.db.get_value("Employee", doc.employee, "grade"))
			) + "<ul>" + "".join(f"<li>{frappe.utils.escape_html(u)}</li>" for u in unmet) + "</ul>"
		)


@frappe.whitelist()
def check(doc: str) -> dict:
	"""Form button "Check Criteria": the inputs and unmet criteria without saving."""
	import json

	promotion = frappe.get_doc(json.loads(doc) if isinstance(doc, str) else doc)
	promotion.check_permission("read" if not promotion.is_new() else "create")
	unmet = evaluate(promotion)
	fields = ("alt_appraisal", "alt_promotion_criteria", "alt_criteria_status", "alt_appraisal_rating",
		"alt_competence_score", "alt_years_in_grade", "alt_trainings_done")
	return {"values": {f: promotion.get(f) for f in fields}, "unmet": unmet}


def throw(message):
	frappe.throw(message, PromotionCriteriaError, title=_("Promotion Criteria Not Met"))
