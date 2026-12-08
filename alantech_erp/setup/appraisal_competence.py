# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Competence objectives on the Appraisal (ClickUp 14yr2e58rx4, parent 14yr2e58rx1).

Appraisal > Competences tab > Competence Objectives (alt_competences, child "Appraisal Competence",
like Appraisal KRA): Competence, Expected Level (from the library, read only), Target Score (1-5)
and Weight %.

Rules (Appraisal validate, so the form, import and the API obey them):
* The picker (competence_query) lists only enabled competences with a level for the employee's
  Grade; the grade is read on the server from the Employee, never from the browser.
* A row's competence must be enabled and have a level for that grade; Expected Level is set from it.
* No competence twice; Target Score 1-5; Weight % above 0; weights total 100% (when there are rows).
* Who may change the rows: the employee being appraised, HR and the reporting manager
  (setup/appraisal_access.py); others see them read only.

Hooks (hooks.py): after_migrate execute (custom fields), Appraisal validate -> validate.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, flt

from alantech_erp.alantech.doctype.competence.competence import MAX_LEVEL, MIN_LEVEL
from alantech_erp.setup.appraisal_access import is_appraisee, is_reviewer

TABLE = "alt_competences"
ROW_FIELDS = ("competence", "target_score", "weight")

CUSTOM_FIELDS = {
	"Appraisal": [
		{
			"fieldname": "alt_competences_tab",
			# KPI ratings and year-end scores follow on this tab (setup/year_end_appraisal.py)
			"label": "KPIs & Competences",
			"fieldtype": "Tab Break",
			"insert_after": "total_score",
		},
		{
			"fieldname": "alt_employee_grade",
			"label": "Grade",
			"fieldtype": "Link",
			"options": "Employee Grade",
			"fetch_from": "employee.grade",
			"read_only": 1,
			"insert_after": "alt_competences_tab",
			"description": "Competences listed for this grade can be picked",
		},
		{
			"fieldname": TABLE,
			"label": "Competence Objectives",
			"fieldtype": "Table",
			"options": "Appraisal Competence",
			"insert_after": "alt_employee_grade",
			"description": "Weights must total 100%",
		},
	],
}


class CompetenceObjectiveError(frappe.ValidationError):
	pass


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)


def employee_grade(employee):
	return employee and frappe.db.get_value("Employee", employee, "grade")


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def competence_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link query: enabled competences with a level for the employee's grade."""
	employee = (filters or {}).get("employee")
	if not (is_appraisee(employee) or is_reviewer(employee)):
		frappe.has_permission("Employee", "read", employee, throw=True)
	grade = employee_grade(employee)
	if not grade:
		return []
	Competence = frappe.qb.DocType("Competence")
	Level = frappe.qb.DocType("Competence Grade Level")
	return (
		frappe.qb.from_(Competence)
		.join(Level)
		.on((Level.parent == Competence.name) & (Level.parenttype == "Competence"))
		.select(Competence.name, Level.expected_level, Competence.description)
		.where(
			(Competence.enabled == 1)
			& (Level.grade == grade)
			& ((Competence.name.like(f"%{txt}%")) | (Competence.description.like(f"%{txt}%")))
		)
		.orderby(Competence.name)
		.limit(cint(page_len))
		.offset(cint(start))
	).run()


@frappe.whitelist()
def get_expected_level(competence: str, grade: str) -> int:
	return cint(
		frappe.db.get_value(
			"Competence Grade Level", {"parenttype": "Competence", "parent": competence, "grade": grade}, "expected_level"
		)
	)


def validate(doc, method=None):
	validate_access(doc)
	rows = doc.get(TABLE) or []
	if not rows:
		return

	grade = employee_grade(doc.employee)
	if not grade:
		throw(_("Set the Grade on employee {0} before adding competence objectives.").format(
			frappe.bold(doc.employee_name or doc.employee)
		))
	doc.alt_employee_grade = grade

	levels = dict(
		frappe.get_all(
			"Competence Grade Level",
			filters={"parenttype": "Competence", "grade": grade, "parent": ("in", [r.competence for r in rows])},
			fields=["parent", "expected_level"],
			as_list=True,
		)
	)
	enabled = set(frappe.get_all("Competence", filters={"enabled": 1, "name": ("in", list(levels))}, pluck="name"))

	seen = set()
	for row in rows:
		label = _("Competence Objectives row {0}").format(row.idx)
		if row.competence in seen:
			throw(_("{0}: {1} is listed more than once.").format(label, frappe.bold(row.competence)))
		seen.add(row.competence)
		if row.competence not in levels or row.competence not in enabled:
			throw(_("{0}: {1} is not a competence for grade {2}.").format(
				label, frappe.bold(row.competence), frappe.bold(grade)
			))
		row.expected_level = cint(levels[row.competence])
		if not MIN_LEVEL <= cint(row.target_score) <= MAX_LEVEL:
			throw(_("{0}: Target Score must be from {1} to {2}.").format(label, MIN_LEVEL, MAX_LEVEL))
		if flt(row.weight) <= 0:
			throw(_("{0}: Weight % must be more than 0.").format(label))

	total = flt(sum(flt(r.weight) for r in rows), 2)
	if abs(total - 100) > 0.001:
		throw(
			_("Competence objective weights add up to {0}%. They must total 100%.").format(total),
			title=_("Weights Must Total 100%"),
		)


def validate_access(doc):
	"""Only the appraisee, HR and the reporting manager change the competence objectives."""
	user = frappe.session.user
	if user == "Administrator" or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if is_appraisee(doc.employee, user) or is_reviewer(doc.employee, user):
		return
	before = None if doc.is_new() else doc.get_doc_before_save()
	if rows_of(doc) != (rows_of(before) if before else []):
		frappe.throw(
			_("Only {0}, HR or the reporting manager can change the competence objectives.").format(
				doc.employee_name or doc.employee
			),
			frappe.PermissionError,
			title=_("Not Allowed"),
		)


def rows_of(doc):
	return [tuple(row.get(f) or None for f in ROW_FIELDS) for row in doc.get(TABLE) or []]


def throw(message, title=None):
	frappe.throw(message, CompetenceObjectiveError, title=title or _("Competence Objectives"))
