# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Goal as a KPI: scorecard objective, target and weight, and the "Goal Approval" workflow
(ClickUp 14yr2e58rx3, parent 14yr2e58rx1; objectives from the Balanced Scorecard, 14yr2e58rx2).

Fields on Goal (custom, after_migrate):
    alt_scorecard_objective   made in setup/balanced_scorecard.py; required on a top-level goal,
                              copied from the parent on a sub-goal (cascade = HRMS parent_goal tree)
    alt_target                Data, required on every goal ("Revenue 5 M", "Complaints < 3 a month")
    alt_weight                Percent, required (> 0, <= 100) on a top-level goal; a sub-goal has none.
                              HRMS scores only top-level goals in the appraisal, so only they carry
                              the weight that must total 100%.

Workflow "Goal Approval" (Goal is not submittable: every state is docstatus 0):
    Draft --Submit--> Submitted --Approve--> Approved --Reopen (HR Manager)--> Draft
                          |
                          +--Reject--> Rejected --Submit--> Submitted
    Submit:  the employee (own goals), HR User, HR Manager. Refused unless the weights of the
             employee's top-level, not archived goals in the Appraisal Cycle total 100%.
    Approve / Reject: the employee's Reports To user, or HR Manager (not on their own goal).
    On Submit the goal is shared (read / write) with the Reports To user, who otherwise cannot open
    a subordinate's goal (Employee user permissions), and gets a bell notification; the employee is
    notified on Approve / Reject. Manager comments: the standard Comment box on the goal.
    Submitted / Approved goals: objective, target, weight, name, KRA, cycle, parent and employee
    are locked except for HR Manager; progress stays editable on an Approved goal.

Hooks (hooks.py): Goal validate -> validate, Goal on_update -> on_update, after_migrate -> execute.
execute() is create-only: fields are updated, the workflow is created only when missing.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

from alantech_erp.setup import manager_approval
from alantech_erp.setup.manager_approval import IS_MANAGER, IS_OWN, NOT_OWN

WORKFLOW = "Goal Approval"
DOCTYPE = "Goal"
HR_MANAGER = "HR Manager"
LOCK_ROLES = {HR_MANAGER, "System Manager"}
LOCKED_STATES = ("Submitted", "Approved")
LOCKED_FIELDS = (
	"goal_name", "alt_scorecard_objective", "alt_target", "alt_weight", "kra", "appraisal_cycle",
	"parent_goal", "employee",
)

CUSTOM_FIELDS = {
	"Goal": [
		{
			"fieldname": "alt_target",
			"label": "Target",
			"fieldtype": "Data",
			"insert_after": "alt_scorecard_objective",
			"reqd": 1,
			"description": "How the goal is measured, e.g. 'Revenue 5 M' or 'Complaints below 3 a month'",
		},
		{
			"fieldname": "alt_weight",
			"label": "Weight %",
			"fieldtype": "Percent",
			"insert_after": "alt_target",
			"depends_on": "eval:!doc.parent_goal",
			"mandatory_depends_on": "eval:!doc.parent_goal",
			"description": "The employee's top-level goals in the cycle must total 100% before submitting",
		},
	],
}

STATES = [
	# state, docstatus (Goal is not submittable), roles allowed to edit
	("Draft", 0, ("Employee", "HR User", HR_MANAGER)),
	("Submitted", 0, (HR_MANAGER,)),
	("Approved", 0, ("Employee", "HR User", HR_MANAGER)),  # progress updates during the year
	("Rejected", 0, ("Employee", "HR User", HR_MANAGER)),
]

TRANSITIONS = [
	# state, action, next state, role, condition
	("Draft", "Submit", "Submitted", "Employee", IS_OWN),
	("Draft", "Submit", "Submitted", "HR User", None),
	("Draft", "Submit", "Submitted", HR_MANAGER, None),
	("Rejected", "Submit", "Submitted", "Employee", IS_OWN),
	("Rejected", "Submit", "Submitted", "HR User", None),
	("Rejected", "Submit", "Submitted", HR_MANAGER, None),
	("Submitted", "Approve", "Approved", "Employee", IS_MANAGER),
	("Submitted", "Reject", "Rejected", "Employee", IS_MANAGER),
	("Submitted", "Approve", "Approved", HR_MANAGER, NOT_OWN),
	("Submitted", "Reject", "Rejected", HR_MANAGER, NOT_OWN),
	("Approved", "Reopen", "Draft", HR_MANAGER, None),
]

STATE_STYLE = {"Draft": None, "Submitted": "Warning", "Approved": "Success", "Rejected": "Danger"}


class GoalKPIError(frappe.ValidationError):
	pass


class GoalWeightError(frappe.ValidationError):
	pass


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	create_workflow()
	# goals made before the workflow: Draft
	if frappe.db.has_column("Goal", "workflow_state"):
		frappe.db.sql("update `tabGoal` set workflow_state = 'Draft' where ifnull(workflow_state, '') = ''")


def create_workflow():
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE)


# --- rules ---------------------------------------------------------------------------------------


def validate(doc, method=None):
	"""Goal validate (after HRMS's own checks)."""
	set_from_parent(doc)
	validate_required(doc)
	validate_locked(doc)
	if state_changed_to(doc, "Submitted"):
		validate_weight_total(doc)


def set_from_parent(doc):
	"""A sub-goal supports its parent's objective and carries no weight of its own."""
	if doc.parent_goal:
		doc.alt_scorecard_objective = frappe.db.get_value("Goal", doc.parent_goal, "alt_scorecard_objective")
		doc.alt_weight = 0


def validate_required(doc):
	missing = []
	if not doc.parent_goal:
		if not doc.appraisal_cycle:
			missing.append(_("Appraisal Cycle"))
		if not doc.alt_scorecard_objective:
			missing.append(_("Scorecard Objective"))
	if not (doc.alt_target or "").strip():
		missing.append(_("Target"))
	if not doc.parent_goal and not flt(doc.alt_weight):
		missing.append(_("Weight %"))
	if missing:
		frappe.throw(
			_("Fill in {0} before saving the goal.").format(", ".join(frappe.bold(m) for m in missing)),
			GoalKPIError,
			title=_("Goal KPI"),
		)
	if not doc.parent_goal and not 0 < flt(doc.alt_weight) <= 100:
		frappe.throw(_("Weight % must be more than 0 and at most 100."), GoalKPIError, title=_("Goal KPI"))


def validate_locked(doc):
	before = None if doc.is_new() else doc.get_doc_before_save()
	if not before or before.get("workflow_state") not in LOCKED_STATES:
		return
	if frappe.session.user == "Administrator" or LOCK_ROLES & set(frappe.get_roles()):
		return
	changed = [doc.meta.get_label(f) for f in LOCKED_FIELDS if (doc.get(f) or None) != (before.get(f) or None)]
	if changed:
		frappe.throw(
			_("The goal is {0}: only HR Manager can change {1}.").format(
				_(before.workflow_state), ", ".join(frappe.bold(c) for c in changed)
			),
			frappe.PermissionError,
			title=_("Goal Locked"),
		)


def state_changed_to(doc, state):
	before = None if doc.is_new() else doc.get_doc_before_save()
	return doc.get("workflow_state") == state and (before.get("workflow_state") if before else None) != state


def weight_total(employee, appraisal_cycle, exclude=None):
	"""Weight % of the employee's top-level, not archived goals in the cycle."""
	filters = {
		"employee": employee,
		"appraisal_cycle": appraisal_cycle,
		"parent_goal": ("is", "not set"),
		"status": ("!=", "Archived"),
	}
	if exclude:
		filters["name"] = ("!=", exclude)
	return flt(sum(flt(w) for w in frappe.get_all("Goal", filters=filters, pluck="alt_weight")), 2)


def validate_weight_total(doc):
	total = weight_total(doc.employee, doc.appraisal_cycle, exclude=None if doc.is_new() else doc.name)
	if not doc.parent_goal and doc.status != "Archived":
		total = flt(total + flt(doc.alt_weight), 2)
	if abs(total - 100) > 0.001:
		frappe.throw(
			_("The weights of {0}'s goals in {1} add up to {2}%. They must total 100% before a goal is submitted.").format(
				frappe.bold(doc.employee_name or doc.employee), frappe.bold(doc.appraisal_cycle), total
			),
			GoalWeightError,
			title=_("Weights Must Total 100%"),
		)


@frappe.whitelist()
def get_weight_total(employee: str, appraisal_cycle: str) -> float:
	"""Form headline: the employee's weight total in the cycle (saved goals)."""
	frappe.has_permission("Employee", "read", employee, throw=True)
	return weight_total(employee, appraisal_cycle)


# --- after save: approver access and notifications -----------------------------------------------


def on_update(doc, method=None):
	"""Goal on_update: share with the Reports To user on Submit; notify approver / employee."""
	before = doc.get_doc_before_save()
	if before and doc.is_group and before.get("alt_scorecard_objective") != doc.alt_scorecard_objective:
		# like HRMS does for the KRA: sub-goals follow the parent's objective
		frappe.db.set_value(
			DOCTYPE, {"parent_goal": doc.name}, "alt_scorecard_objective", doc.alt_scorecard_objective,
			update_modified=False,
		)

	old, new = (before.get("workflow_state") if before else None), doc.get("workflow_state")
	if old == new:
		return

	if new == "Submitted":
		manager = manager_approval.share_with_manager(doc)
		manager_approval.notify(manager, doc, _("Goal {0} of {1} is waiting for your approval").format(
			doc.goal_name, doc.employee_name or doc.employee
		))
	elif new in ("Approved", "Rejected"):
		manager_approval.notify(
			manager_approval.employee_user(doc.employee), doc,
			_("Your goal {0} was {1}").format(doc.goal_name, _(new).lower()),
		)
