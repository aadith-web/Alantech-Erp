# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Appraisal recommendation and effective date (ClickUp 14yr2e58rx7, parent 14yr2e58rx1).

Appraisal > KPIs & Competences tab > Recommendation (custom fields, also in fixtures/custom_field.json):
    Recommendation            Promote / Increase / Merit Bonus / Retain / Develop / Performance Plan
    Effective Date            required with a recommendation; not before the appraisal's (or cycle's) start date
    Recommendation Remarks    the manager's reasons (optional)
    Outcome                   read only: which outcome the recommendation triggers once the appraisal
                              is final (OUTCOMES: Increase -> Salary Adjustment, Merit Bonus -> Merit
                              Bonus, Promote -> Employee Promotion; the others: none)

Rules (Appraisal validate; workflow "Appraisal Review", setup/year_end_appraisal.py):
* Set / changed only by the reporting manager or HR (not the appraisee), while the appraisal is in
  Manager Review or HR Review.
* Recommendation and Effective Date required to Send to HR and to Finalise.
* HR approval = the workflow's Finalise step after HR Review (HR Reviewed By / On); the appraisal is
  then submitted, so the recommendation can no longer change. `approved_recommendation(appraisal)`
  gives the outcome tasks the approved recommendation, or None while not final.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import getdate

from alantech_erp.setup import manager_approval
from alantech_erp.setup.appraisal_access import is_appraisee, is_reviewer

PROMOTE, INCREASE, MERIT_BONUS = "Promote", "Increase", "Merit Bonus"
RECOMMENDATIONS = (PROMOTE, INCREASE, MERIT_BONUS, "Retain", "Develop", "Performance Plan")
OUTCOMES = {INCREASE: "Salary Adjustment", MERIT_BONUS: "Merit Bonus", PROMOTE: "Employee Promotion"}
FIELDS = ("alt_recommendation", "alt_recommendation_effective_date", "alt_recommendation_remarks")
MANAGER_REVIEW, HR_REVIEW, FINAL = "Manager Review", "HR Review", "Finalised"

CUSTOM_FIELDS = {
	"Appraisal": [
		{
			"fieldname": "alt_recommendation_section",
			"label": "Recommendation",
			"fieldtype": "Section Break",
			"insert_after": "alt_hr_reviewed_on",
			"description": "By the reporting manager in Manager Review; approved by HR with Finalise",
		},
		{
			"fieldname": "alt_recommendation",
			"label": "Recommendation",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(RECOMMENDATIONS),
			"in_standard_filter": 1,
			"insert_after": "alt_recommendation_section",
		},
		{
			"fieldname": "alt_recommendation_effective_date",
			"label": "Recommendation Effective Date",
			"fieldtype": "Date",
			"insert_after": "alt_recommendation",
			"mandatory_depends_on": "eval:doc.alt_recommendation",
		},
		{
			"fieldname": "alt_recommendation_outcome",
			"label": "Outcome",
			"fieldtype": "Data",
			"read_only": 1,
			"insert_after": "alt_recommendation_effective_date",
			"description": "Created after the appraisal is final",
		},
		{"fieldname": "alt_recommendation_column", "fieldtype": "Column Break", "insert_after": "alt_recommendation_outcome"},
		{
			"fieldname": "alt_recommendation_remarks",
			"label": "Recommendation Remarks",
			"fieldtype": "Small Text",
			"insert_after": "alt_recommendation_column",
		},
	],
}


class RecommendationError(frappe.ValidationError):
	pass


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)


def validate(doc, method=None):
	"""Appraisal validate (after AlantechAppraisal)."""
	doc.alt_recommendation_outcome = OUTCOMES.get(doc.get("alt_recommendation") or "") or (
		_("None") if doc.get("alt_recommendation") else None
	)
	validate_access(doc)

	date = doc.get("alt_recommendation_effective_date")
	# HRMS fills the appraisal's start date only in the browser: fall back to the cycle's
	start = doc.start_date or (doc.appraisal_cycle and frappe.db.get_value("Appraisal Cycle", doc.appraisal_cycle, "start_date"))
	if date and start and getdate(date) < getdate(start):
		throw(_("Recommendation Effective Date cannot be before the appraisal start date {0}.").format(
			frappe.format(start, "Date")
		))

	old, new = manager_approval.state_change(doc)
	if new != old and new in (HR_REVIEW, FINAL):
		missing = [label for field, label in (
			("alt_recommendation", _("Recommendation")),
			("alt_recommendation_effective_date", _("Recommendation Effective Date")),
		) if not doc.get(field)]
		if missing:
			throw(_("Fill in {0} before the appraisal goes to {1}.").format(
				", ".join(frappe.bold(m) for m in missing), _(new)
			), _("Recommendation Missing"))


def validate_access(doc):
	user = frappe.session.user
	if user == "Administrator" or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	before = None if doc.is_new() else doc.get_doc_before_save()
	values = lambda d: [str(d.get(f) or "") for f in FIELDS]  # noqa: E731
	if values(doc) == (values(before) if before else ["", "", ""]):
		return
	state = (before or doc).get("workflow_state")
	if is_reviewer(doc.employee, user) and not is_appraisee(doc.employee, user) and state in (MANAGER_REVIEW, HR_REVIEW):
		return
	frappe.throw(
		_("The recommendation is set by the reporting manager or HR while the appraisal is in {0} or {1}.").format(
			_(MANAGER_REVIEW), _(HR_REVIEW)
		),
		frappe.PermissionError,
		title=_("Not Allowed"),
	)


def throw(message, title=None):
	frappe.throw(message, RecommendationError, title=title or _("Recommendation"))


def approved_recommendation(appraisal):
	"""For the outcome tasks: (recommendation, effective date) of a final appraisal, else None."""
	values = frappe.db.get_value(
		"Appraisal", appraisal, ["docstatus", "alt_recommendation", "alt_recommendation_effective_date"], as_dict=True
	)
	if not values or values.docstatus != 1 or not values.alt_recommendation:
		return None
	return values.alt_recommendation, values.alt_recommendation_effective_date
