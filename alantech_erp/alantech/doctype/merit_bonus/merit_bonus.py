# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Merit Bonus: who gets a merit bonus in an Appraisal Cycle and how much, paid as Additional Salary
(ClickUp 14yr2e58rx9, parent 14yr2e58rx1).

* Rule: the cycle's Merit Bonus Rule (merit_bonus_rule.py): minimum Overall Rating, bonus % per rating,
  optionally only appraisals recommending Merit Bonus, the salary component, the Basic component.
* "Get Eligible Employees" (fill_employees): one row per finalised Appraisal of the cycle whose
  Overall Rating meets the rule (one per employee); others are not listed. On save every row is
  checked and recomputed: a row that is not eligible (added by hand, rule changed) is refused.
* Amount = Basic x Bonus % of the rating. Basic = the Basic component of the employee's salary
  structure on the payroll date: its formula evaluated with the assignment's base (e.g.
  "base * 40 / 100"), or its fixed amount.
* An employee is paid once per cycle: another submitted Merit Bonus of the cycle with the same
  employee is refused.
* Workflow "Merit Bonus Approval" (execute, create-only):
      Draft --Submit for Approval--> Pending Approval --Approve--> Approved (submitted) --Cancel--> Cancelled
                                            |
                                            +--Reject--> Rejected --Submit for Approval--> ...
  HR User / HR Manager prepare and send; HR Manager approves / rejects; an HR Manager on the list
  cannot approve it. A plain submit() without Approve is refused.
* On approval: a submitted Additional Salary per row (component, amount, payroll date, ref. this
  document), so the next Payroll Entry / Salary Slip of that month pays it; cancelling the Merit Bonus
  cancels them. The bonus letter is the "Merit Bonus Letter" print format (one page per employee).
* execute (after_migrate) also creates the "Merit Bonus" Earning component when missing (not
  pro-rated by payment days).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from alantech_erp.alantech.doctype.merit_bonus_rule.merit_bonus_rule import meets
from alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment import current_assignment
from alantech_erp.setup import manager_approval

DOCTYPE = "Merit Bonus"
WORKFLOW = "Merit Bonus Approval"
COMPONENT = "Merit Bonus"
HR_MANAGER, HR_USER = "HR Manager", "HR User"
DRAFT, PENDING, APPROVED, REJECTED, CANCELLED = "Draft", "Pending Approval", "Approved", "Rejected", "Cancelled"

STATES = [
	(DRAFT, 0, (HR_USER, HR_MANAGER)),
	(PENDING, 0, (HR_MANAGER,)),
	(APPROVED, 1, (HR_MANAGER,)),
	(REJECTED, 0, (HR_USER, HR_MANAGER)),
	(CANCELLED, 2, (HR_MANAGER,)),
]
TRANSITIONS = [
	(DRAFT, "Submit for Approval", PENDING, HR_USER, None),
	(DRAFT, "Submit for Approval", PENDING, HR_MANAGER, None),
	(REJECTED, "Submit for Approval", PENDING, HR_USER, None),
	(REJECTED, "Submit for Approval", PENDING, HR_MANAGER, None),
	(PENDING, "Approve", APPROVED, HR_MANAGER, None),
	(PENDING, "Reject", REJECTED, HR_MANAGER, None),
	(APPROVED, "Cancel", CANCELLED, HR_MANAGER, None),
]
STATE_STYLE = {DRAFT: None, PENDING: "Warning", APPROVED: "Success", REJECTED: "Danger", CANCELLED: "Inverse"}


class MeritBonusError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, MeritBonusError, title=title or _("Merit Bonus"))


class MeritBonus(Document):
	def validate(self):
		rule = self.get_rule()
		self.merit_bonus_rule, self.salary_component = rule.name, rule.salary_component
		seen = set()
		for row in self.employees:
			if row.employee in seen:
				throw(_("Row {0}: {1} is listed more than once.").format(row.idx, frappe.bold(row.employee_name or row.employee)))
			seen.add(row.employee)
			self.set_row(row, rule)
		self.validate_not_paid_twice()
		self.total_employees = len(self.employees)
		self.total_amount = sum(flt(r.amount) for r in self.employees)

	def get_rule(self):
		if not frappe.db.exists("Merit Bonus Rule", self.appraisal_cycle):
			throw(_("Create the Merit Bonus Rule for {0} first.").format(frappe.bold(self.appraisal_cycle)), _("No Rule"))
		return frappe.get_doc("Merit Bonus Rule", self.appraisal_cycle)

	def set_row(self, row, rule):
		appraisal = final_appraisal(row.employee, self.appraisal_cycle)
		eligible, reason = is_eligible(appraisal, rule)
		if not eligible:
			throw(_("Row {0}: {1} is not eligible: {2}").format(row.idx, frappe.bold(row.employee_name or row.employee), reason),
				_("Not Eligible"))
		row.appraisal, row.overall_rating, row.eligible = appraisal.name, appraisal.alt_overall_rating, 1
		row.bonus_percent = rule.bonus_percent(row.overall_rating)
		row.basic = basic_amount(row.employee, rule.basic_component, self.payroll_date)
		row.amount = flt(flt(row.basic) * flt(row.bonus_percent) / 100, 2)

	def validate_not_paid_twice(self):
		Row = frappe.qb.DocType("Merit Bonus Employee")
		Bonus = frappe.qb.DocType(DOCTYPE)
		paid = (
			frappe.qb.from_(Row).join(Bonus).on(Row.parent == Bonus.name)
			.select(Row.employee, Bonus.name)
			.where((Bonus.appraisal_cycle == self.appraisal_cycle) & (Bonus.docstatus == 1) & (Bonus.name != self.name)
				& Row.employee.isin([r.employee for r in self.employees] or [""]))
		).run(as_dict=True)
		if paid:
			throw(_("{0} already got a merit bonus for {1} ({2}).").format(
				frappe.bold(paid[0].employee), frappe.bold(self.appraisal_cycle), paid[0].name
			), _("Already Paid"))

	@frappe.whitelist()
	def fill_employees(self):
		"""Every finalised appraisal of the cycle that meets the rule (replaces the table)."""
		self.check_permission("write")
		rule = self.get_rule()
		self.set("employees", [])
		for appraisal in frappe.get_all(
			"Appraisal", filters={"appraisal_cycle": self.appraisal_cycle, "docstatus": 1},
			fields=["name", "employee", "employee_name", "alt_overall_rating", "alt_recommendation"],
			order_by="employee_name asc",
		):
			if is_eligible(appraisal, rule)[0]:
				row = self.append("employees", {"employee": appraisal.employee, "employee_name": appraisal.employee_name})
				self.set_row(row, rule)
		self.total_employees = len(self.employees)
		self.total_amount = sum(flt(r.amount) for r in self.employees)
		return self

	# --- workflow --------------------------------------------------------------------------------

	def on_update(self):
		old, new = manager_approval.state_change(self)
		if old != new and new == PENDING:
			for user in hr_managers():
				manager_approval.notify(user, self, _("Merit bonus list {0} ({1}) is waiting for your approval").format(
					self.name, self.appraisal_cycle
				))

	def before_submit(self):
		if self.get("workflow_state") != APPROVED or manager_approval.state_change(self)[0] != PENDING:
			throw(_("A merit bonus list is approved only with Approve by HR Manager."), _("Approval Required"))
		own = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
		if own and own in {r.employee for r in self.employees}:
			throw(_("You are on this list: another HR Manager must approve it."), _("Not Allowed"))

	def on_submit(self):
		for row in self.employees:
			additional = frappe.get_doc({
				"doctype": "Additional Salary",
				"employee": row.employee,
				"company": self.company,
				"salary_component": self.salary_component,
				"amount": row.amount,
				"payroll_date": self.payroll_date,
				"overwrite_salary_structure_amount": 1,
				"ref_doctype": DOCTYPE,
				"ref_docname": self.name,
			})
			additional.flags.ignore_permissions = True
			additional.insert()
			additional.submit()
			row.db_set("additional_salary", additional.name, update_modified=False)

	def on_cancel(self):
		for row in self.employees:
			if row.additional_salary and frappe.db.get_value("Additional Salary", row.additional_salary, "docstatus") == 1:
				additional = frappe.get_doc("Additional Salary", row.additional_salary)
				additional.flags.ignore_permissions = True
				additional.cancel()


def hr_managers():
	from frappe.utils.user import get_users_with_role

	return [u for u in get_users_with_role(HR_MANAGER) if u != "Administrator"]


def final_appraisal(employee, cycle):
	return frappe.db.get_value(
		"Appraisal", {"employee": employee, "appraisal_cycle": cycle, "docstatus": 1},
		["name", "employee", "alt_overall_rating", "alt_recommendation"], as_dict=True,
	)


def is_eligible(appraisal, rule):
	if not appraisal:
		return False, _("no finalised appraisal in this cycle")
	if not meets(appraisal.alt_overall_rating, rule.minimum_rating):
		return False, _("Overall Rating {0} is below {1}").format(appraisal.alt_overall_rating or _("(none)"), rule.minimum_rating)
	if cint(rule.require_recommendation) and appraisal.alt_recommendation != "Merit Bonus":
		return False, _("the appraisal does not recommend Merit Bonus")
	return True, None


def basic_amount(employee, component, on_date):
	"""The Basic component's amount in the employee's salary structure on the date."""
	assignment = current_assignment(employee, on_date)
	if not assignment:
		throw(_("{0} has no submitted Salary Structure Assignment on {1}.").format(
			frappe.bold(employee), frappe.format(on_date, "Date")
		), _("No Salary Structure"))
	structure = frappe.db.get_value("Salary Structure Assignment", assignment.name, "salary_structure")
	row = frappe.db.get_value(
		"Salary Detail",
		{"parenttype": "Salary Structure", "parent": structure, "parentfield": "earnings", "salary_component": component},
		["amount_based_on_formula", "formula", "amount"], as_dict=True,
	)
	if not row:
		throw(_("Salary Structure {0} has no {1} component.").format(frappe.bold(structure), frappe.bold(component)))
	if not cint(row.amount_based_on_formula):
		return flt(row.amount)
	data = frappe.get_cached_doc("Employee", employee).as_dict()
	data.update({"base": flt(assignment.base), "variable": 0})
	try:
		return flt(frappe.safe_eval((row.formula or "").strip(), None, data), 2)
	except Exception:
		throw(_("Could not work out {0} from its formula {1} for {2}.").format(
			frappe.bold(component), frappe.bold(row.formula), frappe.bold(employee)
		))


def execute():
	"""after_migrate: the Merit Bonus component and the workflow, create-only."""
	if not frappe.db.exists("Salary Component", COMPONENT):
		frappe.get_doc({
			"doctype": "Salary Component",
			"salary_component": COMPONENT,
			"salary_component_abbr": "MB",
			"type": "Earning",
			"depends_on_payment_days": 0,
			"is_tax_applicable": 1,
			"description": "Merit bonus from the appraisal (Merit Bonus doctype)",
		}).insert(ignore_permissions=True)
	manager_approval.create_workflow(WORKFLOW, DOCTYPE, STATES, TRANSITIONS, STATE_STYLE)
