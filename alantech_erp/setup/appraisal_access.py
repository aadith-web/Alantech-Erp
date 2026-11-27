# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Appraisal: who may change which part.

HRMS lets anyone with write access edit every tab of an Appraisal, so the employee being appraised
could change their own KRA scores, and HR could fill in the employee's self appraisal.
    Self Appraisal tab (self_ratings, reflections)   only the employee being appraised.
    KRAs tab (template, KRAs, goals, remarks) and     HR (HR User / HR Manager / System Manager)
    giving Feedback                                   and the employee's reporting manager.
Everyone else (a basic employee, including the appraisee) sees the KRAs and Feedback read-only.

    get_access(employee)          whitelisted; the flags the form uses to lock fields / hide New Feedback.
    validate(doc)                 Appraisal before_validate: refuses changes the user may not make.
    validate_feedback(doc)        Employee Performance Feedback validate: only HR / reporting manager.
Administrator is exempt (data fixes).
"""

import frappe
from frappe import _

HR_ROLES = ("HR User", "HR Manager", "System Manager")
KRA_FIELDS = ("appraisal_template", "rate_goals_manually", "remarks")
KRA_TABLES = {"appraisal_kra": ("kra", "per_weightage"), "goals": ("kra", "per_weightage", "score")}


def employee_user(employee):
	return employee and frappe.db.get_value("Employee", employee, "user_id")


def is_appraisee(employee, user=None):
	user = user or frappe.session.user
	return bool(employee) and employee_user(employee) == user


def is_reviewer(employee, user=None):
	"""HR, or the employee's reporting manager."""
	user = user or frappe.session.user
	if user == "Administrator" or set(HR_ROLES) & set(frappe.get_roles(user)):
		return True
	reports_to = employee and frappe.db.get_value("Employee", employee, "reports_to")
	return bool(reports_to) and employee_user(reports_to) == user


@frappe.whitelist()
def get_access(employee: str | None = None) -> dict:
	user = frappe.session.user
	reviewer = is_reviewer(employee, user)
	return {
		"can_edit_kras": reviewer,
		"can_give_feedback": reviewer and not is_appraisee(employee, user),
		"can_self_appraise": user == "Administrator" or is_appraisee(employee, user),
	}


def self_appraisal(doc):
	ratings = {row.criteria: float(row.rating or 0) for row in doc.get("self_ratings") or [] if row.rating}
	return ratings, (doc.get("reflections") or "").strip()


def kras(doc):
	values = [doc.get(f) or None for f in KRA_FIELDS]
	for table, columns in KRA_TABLES.items():
		values.append([tuple(row.get(c) or None for c in columns) for row in doc.get(table) or []])
	return values


def validate(doc, method=None):
	user = frappe.session.user
	if user == "Administrator" or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	before = None if doc.is_new() else doc.get_doc_before_save()

	if not is_appraisee(doc.employee, user):
		# a new appraisal (e.g. from the Appraisal Cycle) comes with empty self ratings
		was = self_appraisal(before) if before else ({}, "")
		if self_appraisal(doc) != was:
			frappe.throw(
				_("Only {0} can fill in the Self Appraisal.").format(doc.employee_name or doc.employee),
				frappe.PermissionError,
				title=_("Not Allowed"),
			)

	if before and not is_reviewer(doc.employee, user) and kras(doc) != kras(before):
		frappe.throw(
			_("Only HR or the reporting manager can change the KRAs and goal scores."),
			frappe.PermissionError,
			title=_("Not Allowed"),
		)


def validate_feedback(doc, method=None):
	if frappe.session.user == "Administrator" or is_reviewer(doc.employee):
		return
	frappe.throw(
		_("Only HR or the reporting manager can give feedback on this appraisal."),
		frappe.PermissionError,
		title=_("Not Allowed"),
	)
