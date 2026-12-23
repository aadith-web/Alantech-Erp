# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Year-end appraisal: self and manager ratings, overall score and rating (ClickUp 14yr2e58rx6,
parent 14yr2e58rx1). Builds on Goal KPIs (14yr2e58rx3) and competence objectives (14yr2e58rx4).

Ratings (1-5, Int) on the Appraisal > KPIs & Competences tab:
    KPIs (alt_kpis)               one row per Approved, top-level, not archived Goal of the employee in
                                  the cycle (objective, target, weight, progress), kept in step while the
                                  appraisal is open; Self Rating + Manager Rating.
    Competence Objectives         Self Rating + Manager Rating added to each row.
    Self ratings: only the appraisee, in Self Appraisal. Manager ratings: the reporting manager or HR
    (not the appraisee), in Manager Review / HR Review.

Scores (AlantechAppraisal, so every HRMS recalculation, e.g. a Goal progress update, uses them):
    KPI score          = sum(manager rating x weight %)           out of 5
    Competence score   = sum(manager rating x weight %)           out of 5
    (and the same from the self ratings, shown for comparison)
    Goal Score (HRMS total_score) = KPI score x (100 - c)% + Competence score x c%, c = Appraisal
    Cycle > Competence Weight % (default 30); only one of them when the other has no rows. Without
    KPI / competence rows HRMS's own KRA goal score is kept.
    Final Score: the cycle's formula, which may also use kpi_score, competence_score,
    self_kpi_score and self_competence_score; without a formula the average of the HRMS scores that
    have data (goal score, feedback score when there is feedback, self appraisal score when rated)
    instead of always dividing by 3.
    Overall Rating from the final score: RATING_BANDS.

Workflow "Appraisal Review" (create-only):
    Self Appraisal --Submit Self Appraisal--> Manager Review --Send to HR--> HR Review --Finalise--> Finalised
          ^                                        |  ^                         |                (submitted)
          +-------------Return to Employee---------+  +-----Return to Manager---+
    Submit Self Appraisal: the employee (own), HR User / HR Manager; every self rating filled.
    Send to HR / Return to Employee: the Reports To user, or HR Manager (not their own appraisal);
    every manager rating filled. Finalise / Return to Manager: HR User / HR Manager, not on their own
    appraisal. So an appraisal is final (submitted) only after HR Review; HR Reviewed By / On are set.
    Finalised --Cancel--> Cancelled by HR Manager. The appraisal is shared with the Reports To user
    on Manager Review (an employee only sees their own records); bell notifications at every step.

Hooks: override_doctype_class Appraisal, doc_events Appraisal on_update, after_migrate execute.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, flt, now_datetime
from frappe.utils.user import get_users_with_role

from hrms.hr.doctype.appraisal.appraisal import Appraisal
from hrms.payroll.utils import sanitize_expression

from alantech_erp.setup import manager_approval
from alantech_erp.setup.appraisal_access import is_appraisee, is_reviewer
from alantech_erp.setup.manager_approval import IS_MANAGER, IS_OWN, NOT_OWN

WORKFLOW = "Appraisal Review"
DOCTYPE = "Appraisal"
HR_MANAGER, HR_USER = "HR Manager", "HR User"
SELF, MANAGER, HR_REVIEW, FINAL, CANCELLED = "Self Appraisal", "Manager Review", "HR Review", "Finalised", "Cancelled"
SELF_STATES, MANAGER_STATES = (SELF,), (MANAGER, HR_REVIEW)
KPI_TABLE, COMPETENCE_TABLE = "alt_kpis", "alt_competences"
DEFAULT_COMPETENCE_WEIGHT = 30
TABLE_LABELS = {KPI_TABLE: "KPIs", COMPETENCE_TABLE: "Competence Objectives"}
RATING_LABELS = {"self_rating": "Self Rating", "manager_rating": "Manager Rating"}
MIN_RATING, MAX_RATING = 1, 5

# (lowest final score, rating), highest first
RATING_BANDS = (
	(4.5, "Outstanding"),
	(3.5, "Exceeds Expectations"),
	(2.5, "Meets Expectations"),
	(1.5, "Needs Improvement"),
	(0.01, "Unsatisfactory"),
)

STATES = [
	# state, docstatus, roles allowed to edit
	(SELF, 0, ("Employee", HR_USER, HR_MANAGER)),
	(MANAGER, 0, ("Employee", HR_USER, HR_MANAGER)),
	(HR_REVIEW, 0, (HR_USER, HR_MANAGER)),
	(FINAL, 1, (HR_MANAGER,)),
	(CANCELLED, 2, (HR_MANAGER,)),
]

TRANSITIONS = [
	# state, action, next state, role, condition
	(SELF, "Submit Self Appraisal", MANAGER, "Employee", IS_OWN),
	(SELF, "Submit Self Appraisal", MANAGER, HR_USER, None),
	(SELF, "Submit Self Appraisal", MANAGER, HR_MANAGER, None),
	(MANAGER, "Send to HR", HR_REVIEW, "Employee", IS_MANAGER),
	(MANAGER, "Send to HR", HR_REVIEW, HR_MANAGER, NOT_OWN),
	(MANAGER, "Return to Employee", SELF, "Employee", IS_MANAGER),
	(MANAGER, "Return to Employee", SELF, HR_MANAGER, NOT_OWN),
	(HR_REVIEW, "Finalise", FINAL, HR_USER, NOT_OWN),
	(HR_REVIEW, "Finalise", FINAL, HR_MANAGER, NOT_OWN),
	(HR_REVIEW, "Return to Manager", MANAGER, HR_USER, NOT_OWN),
	(HR_REVIEW, "Return to Manager", MANAGER, HR_MANAGER, NOT_OWN),
	(FINAL, "Cancel", CANCELLED, HR_MANAGER, None),
]

STATE_STYLE = {SELF: None, MANAGER: "Warning", HR_REVIEW: "Primary", FINAL: "Success", CANCELLED: "Inverse"}

CUSTOM_FIELDS = {
	"Appraisal": [
		{
			"fieldname": "alt_overall_rating",
			"label": "Overall Rating",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(r for _s, r in RATING_BANDS),
			"read_only": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": "final_score",
			"description": "From the Final Score: 4.5+ Outstanding, 3.5+ Exceeds, 2.5+ Meets, 1.5+ Needs Improvement, below: Unsatisfactory",
		},
		{
			"fieldname": "alt_kpis_section",
			"label": "KPIs",
			"fieldtype": "Section Break",
			"insert_after": COMPETENCE_TABLE,
		},
		{
			"fieldname": KPI_TABLE,
			"label": "KPIs",
			"fieldtype": "Table",
			"options": "Appraisal KPI",
			"insert_after": "alt_kpis_section",
			"description": "The employee's approved goals in this cycle, filled on save",
		},
		{
			"fieldname": "alt_scores_section",
			"label": "Year-end Scores",
			"fieldtype": "Section Break",
			"insert_after": KPI_TABLE,
		},
		{"fieldname": "alt_kpi_score", "label": "KPI Score", "fieldtype": "Float", "read_only": 1, "insert_after": "alt_scores_section",
		 "description": "Manager ratings x KPI weights (out of 5)"},
		{"fieldname": "alt_competence_score", "label": "Competence Score", "fieldtype": "Float", "read_only": 1, "insert_after": "alt_kpi_score",
		 "description": "Manager ratings x competence weights (out of 5)"},
		{"fieldname": "alt_scores_column", "fieldtype": "Column Break", "insert_after": "alt_competence_score"},
		{"fieldname": "alt_self_kpi_score", "label": "Self KPI Score", "fieldtype": "Float", "read_only": 1, "insert_after": "alt_scores_column"},
		{"fieldname": "alt_self_competence_score", "label": "Self Competence Score", "fieldtype": "Float", "read_only": 1,
		 "insert_after": "alt_self_kpi_score"},
		{"fieldname": "alt_scores_column_2", "fieldtype": "Column Break", "insert_after": "alt_self_competence_score"},
		{"fieldname": "alt_hr_reviewed_by", "label": "HR Reviewed By", "fieldtype": "Link", "options": "User", "read_only": 1,
		 "no_copy": 1, "insert_after": "alt_scores_column_2"},
		{"fieldname": "alt_hr_reviewed_on", "label": "HR Reviewed On", "fieldtype": "Datetime", "read_only": 1, "no_copy": 1,
		 "insert_after": "alt_hr_reviewed_by"},
	],
	"Appraisal Cycle": [
		{
			"fieldname": "alt_competence_weight",
			"label": "Competence Weight %",
			"fieldtype": "Percent",
			"default": str(DEFAULT_COMPETENCE_WEIGHT),
			"insert_after": "kra_evaluation_method",
			"description": "Goal Score = KPI score x (100 - this)% + Competence score x this%",
		},
	],
}


class AppraisalRatingError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, AppraisalRatingError, title=title or _("Year-end Appraisal"))


def overall_rating(final_score):
	score = flt(final_score)
	return next((rating for lowest, rating in RATING_BANDS if score >= lowest), "")


def weighted(rows, field):
	return flt(sum(cint(r.get(field)) * flt(r.weight) / 100 for r in rows), 2)


class AlantechAppraisal(Appraisal):
	def validate(self):
		self.sync_kpis()
		self.validate_ratings()
		super().validate()  # HRMS: ... calculate_total_score, calculate_final_score

	def before_submit(self):
		# Frappe checks workflow transitions only when the state changes: a plain submit() from
		# Self Appraisal / Manager Review would skip HR Review
		if self.get("workflow_state") != FINAL or manager_approval.state_change(self)[0] != HR_REVIEW:
			throw(_("An appraisal becomes final only with Finalise after HR Review."), _("HR Review Required"))
		self.alt_hr_reviewed_by = frappe.session.user
		self.alt_hr_reviewed_on = now_datetime()

	# --- KPI rows --------------------------------------------------------------------------------

	def sync_kpis(self):
		"""One row per approved top-level goal; ratings of rows kept."""
		if self.docstatus != 0 or not (self.employee and self.appraisal_cycle):
			return
		goals = frappe.get_all(
			"Goal",
			filters={
				"employee": self.employee,
				"appraisal_cycle": self.appraisal_cycle,
				"parent_goal": ("is", "not set"),
				"status": ("!=", "Archived"),
				"workflow_state": "Approved",
			},
			fields=["name", "goal_name", "alt_scorecard_objective", "alt_target", "alt_weight", "progress"],
			order_by="creation asc",
		) if frappe.get_meta("Goal").has_field("workflow_state") else []
		existing = {row.goal: row for row in self.get(KPI_TABLE) or []}
		rows = []
		for goal in goals:
			row = existing.get(goal.name) or frappe._dict(goal=goal.name)
			row.update({
				"goal_name": goal.goal_name,
				"scorecard_objective": goal.alt_scorecard_objective,
				"target": goal.alt_target,
				"weight": goal.alt_weight,
				"progress": goal.progress,
			})
			rows.append(row)
		self.set(KPI_TABLE, [r if isinstance(r, dict) else r.as_dict() for r in rows])

	# --- ratings ---------------------------------------------------------------------------------

	def rated_rows(self):
		return [*(self.get(KPI_TABLE) or []), *(self.get(COMPETENCE_TABLE) or [])]

	def validate_ratings(self):
		for row in self.rated_rows():
			for field in ("self_rating", "manager_rating"):
				value = cint(row.get(field))
				if row.get(field) and not MIN_RATING <= value <= MAX_RATING:
					throw(_("{0} row {1}: {2} must be from {3} to {4}.").format(
						TABLE_LABELS[row.parentfield], row.idx, RATING_LABELS[field], MIN_RATING, MAX_RATING
					))
		self.validate_rating_access()
		self.validate_step_complete()

	def validate_rating_access(self):
		user = frappe.session.user
		if user == "Administrator" or frappe.flags.in_install or frappe.flags.in_migrate:
			return
		before = None if self.is_new() else self.get_doc_before_save()
		state = (before or self).get("workflow_state") or SELF

		def ratings(doc, field):
			return [
				(t, row.get("goal") or row.get("competence"), cint(row.get(field)))
				for t in (KPI_TABLE, COMPETENCE_TABLE)
				for row in (doc.get(t) or [])
				if cint(row.get(field))
			]

		def changed(field):
			return sorted(ratings(self, field)) != sorted(ratings(before, field) if before else [])

		if changed("self_rating") and not (is_appraisee(self.employee, user) and state in SELF_STATES):
			frappe.throw(
				_("Self ratings are given by {0} while the appraisal is in {1}.").format(
					self.employee_name or self.employee, _(SELF)
				),
				frappe.PermissionError, title=_("Not Allowed"),
			)
		if changed("manager_rating") and not (
			is_reviewer(self.employee, user) and not is_appraisee(self.employee, user) and state in MANAGER_STATES
		):
			frappe.throw(
				_("Manager ratings are given by the reporting manager or HR while the appraisal is in {0} or {1}.").format(
					_(MANAGER), _(HR_REVIEW)
				),
				frappe.PermissionError, title=_("Not Allowed"),
			)

	def validate_step_complete(self):
		old, new = manager_approval.state_change(self)
		if old == new:
			return
		if new == MANAGER and old == SELF:
			missing = [r for r in self.rated_rows() if not cint(r.self_rating)]
			missing_criteria = [r for r in self.get("self_ratings") or [] if not flt(r.rating)]
			if missing or missing_criteria:
				throw(_("Give every self rating before submitting the self appraisal ({0} missing).").format(
					len(missing) + len(missing_criteria)
				), _("Self Ratings Missing"))
		if new == HR_REVIEW:
			missing = [r for r in self.rated_rows() if not cint(r.manager_rating)]
			if missing:
				throw(_("Give every manager rating before sending to HR ({0} missing).").format(len(missing)),
					_("Manager Ratings Missing"))

	# --- scores ----------------------------------------------------------------------------------

	def calculate_total_score(self):
		super().calculate_total_score()  # HRMS KRA / goal score and its weightage check
		kpis, competences = self.get(KPI_TABLE) or [], self.get(COMPETENCE_TABLE) or []
		self.alt_kpi_score = weighted(kpis, "manager_rating")
		self.alt_competence_score = weighted(competences, "manager_rating")
		self.alt_self_kpi_score = weighted(kpis, "self_rating")
		self.alt_self_competence_score = weighted(competences, "self_rating")
		if not (kpis or competences):
			return
		share = flt(
			frappe.db.get_value("Appraisal Cycle", self.appraisal_cycle, "alt_competence_weight")
			if self.appraisal_cycle else DEFAULT_COMPETENCE_WEIGHT
		)
		if not competences:
			share = 0
		elif not kpis:
			share = 100
		total = flt(self.alt_kpi_score) * (100 - share) / 100 + flt(self.alt_competence_score) * share / 100
		self.total_score = flt(total, self.precision("total_score"))

	def calculate_final_score(self):
		cycle = frappe.get_cached_doc("Appraisal Cycle", self.appraisal_cycle)
		if cycle.calculate_final_score_based_on_formula:
			data = {
				"goal_score": flt(self.total_score),
				"average_feedback_score": flt(self.avg_feedback_score),
				"self_appraisal_score": flt(self.self_score),
				"kpi_score": flt(self.get("alt_kpi_score")),
				"competence_score": flt(self.get("alt_competence_score")),
				"self_kpi_score": flt(self.get("alt_self_kpi_score")),
				"self_competence_score": flt(self.get("alt_self_competence_score")),
			}
			data.update(cycle.as_dict())
			data.update(frappe.get_cached_doc("Employee", self.employee).as_dict())
			data.update(self.as_dict())
			final = frappe.safe_eval(sanitize_expression(cycle.final_score_formula), data)
		else:
			parts = [flt(self.total_score)]
			if frappe.db.count("Employee Performance Feedback", {"appraisal": self.name, "docstatus": 1}) if not self.is_new() else 0:
				parts.append(flt(self.avg_feedback_score))
			if any(flt(r.rating) for r in self.get("self_ratings") or []):
				parts.append(flt(self.self_score))
			final = sum(parts) / len(parts)
		self.final_score = flt(final, self.precision("final_score"))
		self.alt_overall_rating = overall_rating(self.final_score)


# --- workflow: access and notifications -----------------------------------------------------------


def on_update(doc, method=None):
	"""Appraisal on_update: share with the Reports To user on Manager Review; notify each step."""
	old, new = manager_approval.state_change(doc)
	if old == new or not new:
		return
	name = doc.employee_name or doc.employee
	if new == MANAGER:
		manager = manager_approval.share_with_manager(doc)
		if not manager:  # no Reports To with a login: HR takes the manager's step
			notify_hr(doc, _("{0} has no reporting manager with a login: the Manager Review is with HR").format(name))
		elif old == SELF:
			manager_approval.notify(manager, doc, _("Self appraisal of {0} is ready for your review").format(name))
		else:
			manager_approval.notify(manager, doc, _("Appraisal of {0} was returned to you by HR").format(name))
	elif new == SELF:
		manager_approval.notify(manager_approval.employee_user(doc.employee), doc,
			_("Your appraisal {0} was returned for changes").format(doc.name))
	elif new == HR_REVIEW:
		notify_hr(doc, _("Appraisal of {0} is ready for HR review").format(name))


def notify_hr(doc, subject):
	for user in get_users_with_role(HR_MANAGER):
		if user != "Administrator":
			manager_approval.notify(user, doc, subject)


def on_submit(doc, method=None):
	manager_approval.notify(manager_approval.employee_user(doc.employee), doc,
		_("Your appraisal {0} is final: {1}").format(doc.name, doc.get("alt_overall_rating") or doc.final_score))


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE)
	# appraisals made before the workflow
	if frappe.db.has_column("Appraisal", "workflow_state"):
		for docstatus, state in ((0, SELF), (1, FINAL), (2, CANCELLED)):
			frappe.db.sql(
				"update `tabAppraisal` set workflow_state = %s where docstatus = %s and ifnull(workflow_state, '') = ''",
				(state, docstatus),
			)
