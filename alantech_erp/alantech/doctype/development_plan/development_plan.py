# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Development Plan (ICDP: Individual Competence Development Plan), ClickUp 14yr2e58rx5, parent 14yr2e58rx1.

The employee builds the plan for an Appraisal Cycle: one row per development activity (Skill,
Type, Action, Training Event, Due Date, Status). "Get Skill Gaps" (get_skill_gaps) adds the skills
of the employee's Designation (Designation Skill) and of their Employee Skill Map that are below
PROFICIENT stars (or not assessed), with the current level.

Workflow "Development Plan Approval" (execute, create-only):
    Draft --Submit--> Submitted --Approve--> Approved (submitted) --Cancel (HR Manager)--> Cancelled
                          |
                          +--Reject--> Rejected --Submit--> Submitted
    Submit: the employee (own plan), HR User, HR Manager. Approve / Reject: the employee's Reports To
    user, or HR Manager (not on their own plan). On Submit the plan is shared with the Reports To
    user (read / write / submit) and they get a bell notification; the employee is notified on
    Approve / Reject. Activity Status stays editable after approval.

On approval (on_submit), every Training activity:
    with a Training Event   the employee is added to the event's attendees and an Employee Training
                            row (event, date) to their Employee Skill Map (created when missing);
    without one             a Draft Training Event is created as the request (the employee as
                            attendee, the due date, "To be confirmed" location) and linked to the
                            row; HR Managers get a bell notification to schedule and submit it.

Rules: one plan per employee and cycle (cancelled ones aside); at least one activity; a Training
Event only on Training activities and not a cancelled one.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_datetime, getdate
from frappe.utils.user import get_users_with_role

from alantech_erp.setup import manager_approval
from alantech_erp.setup.appraisal_access import is_appraisee, is_reviewer
from alantech_erp.setup.manager_approval import IS_MANAGER, IS_OWN, NOT_OWN

DOCTYPE = "Development Plan"
WORKFLOW = "Development Plan Approval"
HR_MANAGER = "HR Manager"
TRAINING = "Training"
PROFICIENT = 3  # stars (of 5) in the Employee Skill Map: below this is a skill gap
ADDED, REQUESTED = "Added to Training Event", "Training Event Requested"
EDITORS = ("Employee", "HR User", HR_MANAGER)

STATES = [
	# state, docstatus, roles allowed to edit
	("Draft", 0, EDITORS),
	("Submitted", 0, (HR_MANAGER,)),
	("Approved", 1, EDITORS),  # activity status updates
	("Rejected", 0, EDITORS),
	("Cancelled", 2, (HR_MANAGER,)),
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
	("Approved", "Cancel", "Cancelled", HR_MANAGER, None),
]

STATE_STYLE = {"Draft": None, "Submitted": "Warning", "Approved": "Success", "Rejected": "Danger", "Cancelled": "Inverse"}


class DevelopmentPlanError(frappe.ValidationError):
	pass


class DevelopmentPlan(Document):
	def validate(self):
		self.approver = manager_approval.manager_user(self.employee)
		self.validate_one_per_cycle()
		self.validate_activities()

	def on_update(self):
		old, new = manager_approval.state_change(self)
		if old == new:
			return
		if new == "Submitted":
			manager = manager_approval.share_with_manager(self, submit=1)
			manager_approval.notify(manager, self, _("Development plan of {0} is waiting for your approval").format(
				self.employee_name or self.employee
			))
		elif new == "Rejected":
			self.notify_employee(_("Your development plan {0} was rejected").format(self.name))

	def before_submit(self):
		# Frappe checks workflow transitions only when the state changes: a plain submit() would skip
		# the manager's approval (and create the training records)
		if self.get("workflow_state") != "Approved" or manager_approval.state_change(self)[0] != "Submitted":
			throw(_("A development plan is approved only with Approve by the reporting manager or HR Manager."),
				_("Approval Required"))

	def on_submit(self):
		self.create_training_records()
		self.notify_employee(_("Your development plan {0} was approved").format(self.name))

	def notify_employee(self, subject):
		manager_approval.notify(manager_approval.employee_user(self.employee), self, subject)

	def validate_one_per_cycle(self):
		other = frappe.db.get_value(
			DOCTYPE,
			{
				"employee": self.employee,
				"appraisal_cycle": self.appraisal_cycle,
				"docstatus": ("<", 2),
				"name": ("!=", self.name),
			},
		)
		if other:
			throw(_("{0} already has development plan {1} for {2}.").format(
				frappe.bold(self.employee_name or self.employee), frappe.bold(other), frappe.bold(self.appraisal_cycle)
			), _("Duplicate Plan"))

	def validate_activities(self):
		if not self.activities:
			throw(_("Add at least one development activity."))
		levels = current_levels(self.employee)
		for row in self.activities:
			row.current_level = levels.get(row.skill, 0)
			if row.activity_type != TRAINING:
				row.training_event = None
				continue
			if row.training_event:
				status, docstatus = frappe.db.get_value(
					"Training Event", row.training_event, ["event_status", "docstatus"]
				) or (None, None)
				if status == "Cancelled" or docstatus == 2:
					throw(_("Activities row {0}: Training Event {1} is cancelled.").format(
						row.idx, frappe.bold(row.training_event)
					))

	# --- on approval ------------------------------------------------------------------------------

	def create_training_records(self):
		requested = []
		for row in self.activities:
			if row.activity_type != TRAINING or row.training_result:
				continue
			if row.training_event:
				add_attendee(row.training_event, self.employee)
				add_employee_training(self.employee, row.training_event)
				row.db_set("training_result", ADDED, update_modified=False)
			else:
				event = self.request_training_event(row)
				row.db_set({"training_event": event, "training_result": REQUESTED}, update_modified=False)
				requested.append(event)

		for user in get_users_with_role(HR_MANAGER) if requested else []:
			if user != "Administrator":
				manager_approval.notify(user, self, _("Training requested in development plan {0} of {1}: {2}").format(
					self.name, self.employee_name or self.employee, ", ".join(requested)
				))

	def request_training_event(self, row):
		due = getdate(row.due_date)
		event = frappe.get_doc({
			"doctype": "Training Event",
			"event_name": _("{0} - {1} ({2} #{3})").format(row.skill, self.employee_name or self.employee, self.name, row.idx),
			"event_status": "Scheduled",
			"type": "Seminar",
			"company": self.company,
			"location": _("To be confirmed"),
			"start_time": get_datetime(f"{due} 09:00:00"),
			"end_time": get_datetime(f"{due} 17:00:00"),
			"introduction": _("Requested by development plan {0}: {1}").format(self.name, row.action),
			"employees": [{"employee": self.employee, "status": "Open"}],
		})
		event.flags.ignore_permissions = True
		event.insert()
		return event.name


def throw(message, title=None):
	frappe.throw(message, DevelopmentPlanError, title=title or _("Development Plan"))


def add_attendee(event_name, employee):
	event = frappe.get_doc("Training Event", event_name)
	if any(row.employee == employee for row in event.employees):
		return
	event.append("employees", {"employee": employee, "status": "Open"})
	event.flags.ignore_permissions = True
	event.save()  # employees may change after submit (allow_on_submit in HRMS)


def add_employee_training(employee, event_name):
	if frappe.db.exists("Employee Skill Map", employee):
		skill_map = frappe.get_doc("Employee Skill Map", employee)
	else:
		skill_map = frappe.get_doc({"doctype": "Employee Skill Map", "employee": employee})
	if any(row.training == event_name for row in skill_map.trainings):
		return
	start = frappe.db.get_value("Training Event", event_name, "start_time")
	skill_map.append("trainings", {"training": event_name, "training_date": getdate(start) if start else None})
	skill_map.flags.ignore_permissions = True
	skill_map.save()


# --- skill gaps -----------------------------------------------------------------------------------


def stars(proficiency):
	"""Rating fields store 0-1 (fraction of 5 stars); older data may hold whole stars."""
	value = flt(proficiency)
	return cint(round(value * 5)) if value <= 1 else cint(value)


def current_levels(employee):
	return {
		row.skill: stars(row.proficiency)
		for row in frappe.get_all(
			"Employee Skill", filters={"parenttype": "Employee Skill Map", "parent": employee},
			fields=["skill", "proficiency"],
		)
	}


@frappe.whitelist()
def get_skill_gaps(employee: str) -> list[dict]:
	"""Skills of the employee's designation or skill map below PROFICIENT stars, weakest first."""
	if not (is_appraisee(employee) or is_reviewer(employee)):
		frappe.has_permission("Employee", "read", employee, throw=True)
	levels = current_levels(employee)
	designation = frappe.db.get_value("Employee", employee, "designation")
	skills = list(levels)
	if designation:
		skills += frappe.get_all(
			"Designation Skill", filters={"parenttype": "Designation", "parent": designation}, pluck="skill"
		)
	gaps, seen = [], set()
	for skill in skills:
		if skill and skill not in seen and levels.get(skill, 0) < PROFICIENT:
			gaps.append({"skill": skill, "current_level": levels.get(skill, 0)})
		seen.add(skill)
	return sorted(gaps, key=lambda g: (g["current_level"], g["skill"]))


def execute():
	"""after_migrate: the workflow, create-only."""
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE)
