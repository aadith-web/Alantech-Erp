# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Long Service Award: 10, 15, 20, 25 and 30 years of service (ClickUp 14yr2e58rxb, parent 14yr2e58rx1).

* One record per employee and milestone: named LSA-<employee>-<years>, so a second one cannot exist
  (also checked with a clear message; a cancelled one may be amended).
* Daily job (hooks.py scheduler_events daily -> create_awards): for every active employee with a Date
  of Joining, every milestone reached (Date of Joining + years <= today) without a record gets a
  Draft award; HR Managers get one bell notification listing them. Running it again creates nothing.
  On the first run, milestones reached earlier also get a Draft (HR rejects those already given).
* Workflow "Long Service Award" on the Status field (execute, create-only):
      Draft --Approve (HR Manager)--> Approved (submitted) --Mark Awarded (HR User / HR Manager)--> Awarded
        |                                   |                                                       |
        +--Reject (HR Manager)--> Rejected  +------------Cancel (HR Manager)--> Cancelled <----------+
  Award Date (today when empty) and Award Details can be filled after approval (HR User has the
  submit right for that; approving stays HR Manager's: only the Approve transition submits, a plain
  submit() is refused). A record for a milestone not yet reached is refused.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_years, getdate, today
from frappe.utils.user import get_users_with_role

from alantech_erp.setup import manager_approval

DOCTYPE = "Long Service Award"
WORKFLOW = "Long Service Award"
MILESTONES = (10, 15, 20, 25, 30)
HR_MANAGER, HR_USER = "HR Manager", "HR User"
DRAFT, APPROVED, AWARDED, REJECTED, CANCELLED = "Draft", "Approved", "Awarded", "Rejected", "Cancelled"
STATE_FIELD = "status"

STATES = [
	(DRAFT, 0, (HR_USER, HR_MANAGER)),
	(APPROVED, 1, (HR_USER, HR_MANAGER)),  # award date / details after approval
	(AWARDED, 1, (HR_MANAGER,)),
	(REJECTED, 0, (HR_MANAGER,)),
	(CANCELLED, 2, (HR_MANAGER,)),
]
TRANSITIONS = [
	(DRAFT, "Approve", APPROVED, HR_MANAGER, None),
	(DRAFT, "Reject", REJECTED, HR_MANAGER, None),
	(APPROVED, "Mark Awarded", AWARDED, HR_USER, None),
	(APPROVED, "Mark Awarded", AWARDED, HR_MANAGER, None),
	(APPROVED, "Cancel", CANCELLED, HR_MANAGER, None),
	(AWARDED, "Cancel", CANCELLED, HR_MANAGER, None),
]
STATE_STYLE = {DRAFT: None, APPROVED: "Primary", AWARDED: "Success", REJECTED: "Danger", CANCELLED: "Inverse"}


class LongServiceAwardError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, LongServiceAwardError, title=title or _("Long Service Award"))


def milestone_date(date_of_joining, years):
	return getdate(add_years(getdate(date_of_joining), int(years)))


class LongServiceAward(Document):
	def validate(self):
		joining = frappe.db.get_value("Employee", self.employee, "date_of_joining")
		if not joining:
			throw(_("Set the Date of Joining of {0} first.").format(frappe.bold(self.employee_name or self.employee)))
		self.date_of_joining = joining
		self.milestone_date = milestone_date(joining, self.milestone_years)
		if self.is_new() and self.milestone_date > getdate(today()):
			throw(_("{0} reaches {1} years of service on {2}.").format(
				frappe.bold(self.employee_name or self.employee), self.milestone_years, frappe.format(self.milestone_date, "Date")
			), _("Milestone Not Reached"))
		other = frappe.db.get_value(
			DOCTYPE,
			{"employee": self.employee, "milestone_years": self.milestone_years, "docstatus": ("<", 2), "name": ("!=", self.name)},
		)
		if other:
			throw(_("{0} already has the {1}-year award {2}.").format(
				frappe.bold(self.employee_name or self.employee), self.milestone_years, frappe.bold(other)
			), _("Duplicate Award"))

	def before_submit(self):
		if self.status != APPROVED or manager_approval.state_change(self, STATE_FIELD)[0] != DRAFT:
			throw(_("A long service award is approved only with Approve by HR Manager."), _("Approval Required"))

	def before_update_after_submit(self):
		old, new = manager_approval.state_change(self, STATE_FIELD)
		if new == AWARDED and old != AWARDED and not self.award_date:
			self.award_date = today()


def create_awards(on_date=None):
	"""Daily: a Draft award for every reached milestone without one. Returns the new names."""
	on_date = getdate(on_date or today())
	existing = {
		(row.employee, str(row.milestone_years))
		for row in frappe.get_all(DOCTYPE, fields=["employee", "milestone_years"])  # any status: never twice
	}
	created = []
	for employee in frappe.get_all(
		"Employee", filters={"status": "Active", "date_of_joining": ("is", "set")},
		fields=["name", "employee_name", "date_of_joining"],
	):
		for years in MILESTONES:
			if milestone_date(employee.date_of_joining, years) > on_date:
				break
			if (employee.name, str(years)) in existing:
				continue
			award = frappe.get_doc({"doctype": DOCTYPE, "employee": employee.name, "milestone_years": str(years)})
			award.flags.ignore_permissions = True
			award.insert()
			created.append(award)
	if created:
		subject = _("Long service awards to approve: {0}").format(
			", ".join(f"{a.employee_name} ({a.milestone_years} years)" for a in created)
		)
		for user in get_users_with_role(HR_MANAGER):
			if user != "Administrator":
				manager_approval.notify(user, created[0], subject[:240])
	return [a.name for a in created]


def execute():
	"""after_migrate: the workflow on Status, create-only."""
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE, state_field=STATE_FIELD)
