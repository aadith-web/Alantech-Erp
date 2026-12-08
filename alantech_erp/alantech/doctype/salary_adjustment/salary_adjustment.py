# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Salary Adjustment: a new base salary from an approved "Increase" recommendation, within the grade's
band (ClickUp 14yr2e58rx8, parent 14yr2e58rx1; recommendation: 14yr2e58rx7).

* Made from a finalised Appraisal whose Recommendation is Increase ("Create > Salary Adjustment" on
  the appraisal, make_from_appraisal); one per appraisal (cancelled ones aside). Employee, grade,
  company and Effective Date (the recommendation's) come from the appraisal.
* Current Base: the employee's submitted Salary Structure Assignment on the effective date.
* Band: the grade's Minimum / Maximum Gross (Employee Grade, setup/employee_grade.py; agreed with HR
  instead of a separate Salary Band doctype, so the bands are kept in one place). Blank / 0 maximum:
  no upper limit. Proposed Base outside the band, or not above the current base, is refused on save.
* Workflow "Salary Adjustment Approval" (execute, create-only):
      Draft --Send to HR--> HR Approval --Approve--> Approved (submitted) --Cancel--> Cancelled
                                 |
                                 +--Reject--> Rejected --Send to HR--> HR Approval
  Draft / Send to HR: the employee's reporting manager (or HR User / HR Manager). Approve / Reject:
  HR Manager, not on their own salary. A plain submit() without Approve is refused.
* On approval (on_submit): a copy of the current Salary Structure Assignment (same structure, cost
  centers, tax slab, state ...) with From Date = Effective Date and Base = Proposed Base, submitted,
  so payroll uses the new base from the effective date. Cancelling the adjustment cancels it.
* Who sees it (salary data): HR (HR User / HR Manager / System Manager) and the employee's
  reporting manager; not the employee (has_permission / get_permission_query_conditions).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from alantech_erp.setup import manager_approval
from alantech_erp.setup.manager_approval import IS_MANAGER, NOT_OWN

DOCTYPE = "Salary Adjustment"
WORKFLOW = "Salary Adjustment Approval"
INCREASE = "Increase"
HR_MANAGER, HR_USER = "HR Manager", "HR User"
HR_ROLES = {HR_MANAGER, HR_USER, "System Manager"}
DRAFT, HR_APPROVAL, APPROVED, REJECTED, CANCELLED = "Draft", "HR Approval", "Approved", "Rejected", "Cancelled"

STATES = [
	# state, docstatus, roles allowed to edit
	(DRAFT, 0, ("Employee", HR_USER, HR_MANAGER)),
	(HR_APPROVAL, 0, (HR_MANAGER,)),
	(APPROVED, 1, (HR_MANAGER,)),
	(REJECTED, 0, ("Employee", HR_USER, HR_MANAGER)),
	(CANCELLED, 2, (HR_MANAGER,)),
]

TRANSITIONS = [
	# state, action, next state, role, condition
	(DRAFT, "Send to HR", HR_APPROVAL, "Employee", IS_MANAGER),
	(DRAFT, "Send to HR", HR_APPROVAL, HR_USER, NOT_OWN),
	(DRAFT, "Send to HR", HR_APPROVAL, HR_MANAGER, NOT_OWN),
	(REJECTED, "Send to HR", HR_APPROVAL, "Employee", IS_MANAGER),
	(REJECTED, "Send to HR", HR_APPROVAL, HR_USER, NOT_OWN),
	(REJECTED, "Send to HR", HR_APPROVAL, HR_MANAGER, NOT_OWN),
	(HR_APPROVAL, "Approve", APPROVED, HR_MANAGER, NOT_OWN),
	(HR_APPROVAL, "Reject", REJECTED, HR_MANAGER, NOT_OWN),
	(APPROVED, "Cancel", CANCELLED, HR_MANAGER, None),
]

STATE_STYLE = {DRAFT: None, HR_APPROVAL: "Warning", APPROVED: "Success", REJECTED: "Danger", CANCELLED: "Inverse"}


class SalaryAdjustmentError(frappe.ValidationError):
	pass


class OutsideBandError(SalaryAdjustmentError):
	pass


def throw(message, exc=SalaryAdjustmentError, title=None):
	frappe.throw(message, exc, title=title or _("Salary Adjustment"))


class SalaryAdjustment(Document):
	def validate(self):
		self.approver = manager_approval.manager_user(self.employee)
		self.validate_appraisal()
		self.set_current_base()
		self.set_band()
		self.validate_proposed_base()

	def validate_appraisal(self):
		values = frappe.db.get_value(
			"Appraisal", self.appraisal,
			["docstatus", "employee", "alt_recommendation", "alt_recommendation_effective_date"], as_dict=True,
		)
		if not values or values.docstatus != 1 or values.alt_recommendation != INCREASE:
			throw(_("Appraisal {0} is not a finalised appraisal recommending {1}.").format(
				frappe.bold(self.appraisal), frappe.bold(_(INCREASE))
			))
		self.employee = values.employee
		self.effective_date = values.alt_recommendation_effective_date
		other = frappe.db.get_value(
			DOCTYPE, {"appraisal": self.appraisal, "docstatus": ("<", 2), "name": ("!=", self.name)}
		)
		if other:
			throw(_("Appraisal {0} already has salary adjustment {1}.").format(
				frappe.bold(self.appraisal), frappe.bold(other)
			), title=_("Duplicate Adjustment"))

	def set_current_base(self):
		assignment = current_assignment(self.employee, self.effective_date)
		if not assignment:
			throw(_("{0} has no submitted Salary Structure Assignment on {1} to adjust.").format(
				frappe.bold(self.employee_name or self.employee), frappe.format(self.effective_date, "Date")
			), title=_("No Salary Structure"))
		if self.docstatus == 0:
			self.current_assignment, self.current_base = assignment.name, assignment.base

	def set_band(self):
		self.grade = frappe.db.get_value("Employee", self.employee, "grade")
		if not self.grade:
			throw(_("Set the Grade on employee {0} first: the salary band comes from it.").format(
				frappe.bold(self.employee_name or self.employee)
			))
		self.band_min, self.band_max = frappe.db.get_value(
			"Employee Grade", self.grade, ["alt_min_gross", "alt_max_gross"]
		) or (0, 0)
		if not flt(self.band_min) and not flt(self.band_max):
			throw(_("Grade {0} has no salary band: set its Minimum / Maximum Gross.").format(frappe.bold(self.grade)))

	def validate_proposed_base(self):
		proposed, low, high = flt(self.proposed_base), flt(self.band_min), flt(self.band_max)
		if proposed < low or (high and proposed > high):
			band = _("{0} to {1}").format(fmt(low), fmt(high)) if high else _("{0} or more").format(fmt(low))
			throw(
				_("Proposed Base {0} is outside the band of grade {1}: {2}.").format(fmt(proposed), frappe.bold(self.grade), band),
				OutsideBandError, _("Outside Salary Band"),
			)
		if proposed <= flt(self.current_base):
			throw(_("Proposed Base {0} must be more than the Current Base {1}.").format(
				fmt(proposed), fmt(self.current_base)
			), title=_("Not an Increase"))
		self.increase_amount = proposed - flt(self.current_base)
		self.increase_percent = flt(self.increase_amount * 100 / flt(self.current_base), 2) if flt(self.current_base) else 0

	# --- workflow --------------------------------------------------------------------------------

	def on_update(self):
		old, new = manager_approval.state_change(self)
		if old == new:
			return
		name = self.employee_name or self.employee
		if new == HR_APPROVAL:
			for user in hr_managers():
				manager_approval.notify(user, self, _("Salary adjustment of {0} is waiting for your approval").format(name))
		elif new == REJECTED:
			manager_approval.notify(self.approver, self, _("Salary adjustment of {0} was rejected").format(name))

	def before_submit(self):
		# Frappe checks workflow transitions only when the state changes: a plain submit() would skip HR
		if self.get("workflow_state") != APPROVED or manager_approval.state_change(self)[0] != HR_APPROVAL:
			throw(_("A salary adjustment is approved only with Approve by HR Manager."), title=_("Approval Required"))

	def on_submit(self):
		self.db_set("salary_structure_assignment", self.create_assignment())
		manager_approval.notify(self.approver, self, _("Salary adjustment of {0} approved: {1} from {2}").format(
			self.employee_name or self.employee, fmt(self.proposed_base), frappe.format(self.effective_date, "Date")
		))

	def on_cancel(self):
		if self.salary_structure_assignment:
			assignment = frappe.get_doc("Salary Structure Assignment", self.salary_structure_assignment)
			if assignment.docstatus == 1:
				assignment.flags.ignore_permissions = True
				assignment.cancel()

	def create_assignment(self):
		current = frappe.get_doc("Salary Structure Assignment", self.current_assignment)
		new = frappe.copy_doc(current)
		new.from_date = self.effective_date
		new.base = self.proposed_base
		if new.meta.has_field("alt_sub_band"):
			new.alt_sub_band = None  # the new base is not a sub band amount
		new.flags.ignore_permissions = True
		new.insert()
		new.add_comment("Comment", _("Created by salary adjustment {0} (appraisal {1}).").format(self.name, self.appraisal))
		new.submit()
		return new.name


def fmt(value):
	return frappe.format(flt(value), {"fieldtype": "Currency"})


def hr_managers():
	from frappe.utils.user import get_users_with_role

	return [u for u in get_users_with_role(HR_MANAGER) if u != "Administrator"]


def current_assignment(employee, on_date):
	rows = frappe.get_all(
		"Salary Structure Assignment",
		filters={"employee": employee, "docstatus": 1, "from_date": ("<=", getdate(on_date))},
		fields=["name", "base"], order_by="from_date desc, creation desc", limit=1,
	)
	return rows[0] if rows else None


@frappe.whitelist()
def make_from_appraisal(source_name: str):
	"""'Create > Salary Adjustment' on a finalised appraisal recommending Increase (unsaved)."""
	appraisal = frappe.get_doc("Appraisal", source_name)
	appraisal.check_permission("read")
	doc = frappe.new_doc(DOCTYPE)
	doc.appraisal = appraisal.name
	doc.employee = appraisal.employee
	if not has_permission(doc, "create"):
		frappe.throw(_("Only HR or the employee's reporting manager can propose a salary adjustment."), frappe.PermissionError)
	doc.update({
		"employee_name": appraisal.employee_name,
		"company": appraisal.company,
		"effective_date": appraisal.get("alt_recommendation_effective_date"),
	})
	assignment = current_assignment(appraisal.employee, doc.effective_date) if doc.effective_date else None
	if assignment:
		doc.current_assignment, doc.current_base = assignment.name, assignment.base
	return doc


# --- who sees it ----------------------------------------------------------------------------------


def is_hr(user):
	return user == "Administrator" or bool(HR_ROLES & set(frappe.get_roles(user)))


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if is_hr(user):
		return ""
	return f"`tab{DOCTYPE}`.`approver` = {frappe.db.escape(user)}"


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_hr(user):
		return True
	# on insert the employee is not fetched from the appraisal yet (permission is checked first)
	employee = doc.get("employee") or (
		doc.get("appraisal") and frappe.db.get_value("Appraisal", doc.appraisal, "employee")
	)
	return bool(employee) and manager_approval.manager_user(employee) == user


def execute():
	"""after_migrate: the workflow, create-only."""
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE)
