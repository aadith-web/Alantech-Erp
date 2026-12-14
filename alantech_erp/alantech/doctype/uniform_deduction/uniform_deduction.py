# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Uniform deduction on resignation within the set years (ClickUp 14yr2e58xa2).

- Uniform Issue Settings > Uniform Deduction Period (Years); 0 turns it off. Deduction Rule: Full
  Uniform Value (total of the uniforms issued in the period, the default) or Fixed Amount (once per
  resignation).
- Employee on_update (hooks.py): when Resignation Letter Date or Relieving Date is set or changed, the
  employee's submitted Employee Uniform Issues dated within the period before the resignation date
  (Resignation Letter Date, else Relieving Date) are looked up. If there are any, a Uniform Deduction
  is raised as Pending Confirmation and every HR Manager is notified (bell, plus email when outgoing
  email is set up); the notification opens it. Nothing is raised for uniforms outside the period.
- Confirm (HR Manager, on the Uniform Deduction): creates and submits an Additional Salary with the
  "Uniform Deduction" Deduction component (created on first use) on the next open payroll date, not
  after the Relieving Date, so the final salary slip deducts it. Skip, or no answer: nothing is
  deducted; a Skipped one can still be confirmed later. The Employee form shows it to HR (employee.js).
- One open deduction per employee: a pending one is refreshed when the dates change; a confirmed or
  skipped one is kept as decided.
- Withdrawn resignation (both dates cleared on the Employee): the deduction is Cancelled and its
  Additional Salary cancelled; refused with a message when a submitted Salary Slip already deducted it.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_years, cstr, flt, fmt_money, formatdate, get_link_to_form, getdate, now_datetime, nowdate

DOCTYPE = "Uniform Deduction"
SETTINGS = "Uniform Issue Settings"
COMPONENT, COMPONENT_ABBR = "Uniform Deduction", "UNIDED"
PENDING, CONFIRMED, SKIPPED, CANCELLED = "Pending Confirmation", "Confirmed", "Skipped", "Cancelled"
EXIT_FIELDS = ("resignation_letter_date", "relieving_date")
DECIDE_ROLES = ("HR Manager", "System Manager")
FULL_VALUE, FIXED = "Full Uniform Value", "Fixed Amount"


class UniformDeductionError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, UniformDeductionError, title=title or _("Uniform Deduction"))


class UniformDeduction(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status != self.status and not self.flags.status_change:
			throw(_("Use Confirm or Skip to change the status of a Uniform Deduction."))
		if before and self.status not in (PENDING, SKIPPED) and flt(before.deduction_amount) != flt(self.deduction_amount) \
				and not self.flags.status_change:
			throw(_("The Deduction Amount cannot be changed once the deduction is {0}.").format(_(self.status)))
		if flt(self.deduction_amount) < 0:
			throw(_("Deduction Amount cannot be negative."))

	def on_trash(self):
		if self.status == CONFIRMED:
			throw(_("A confirmed Uniform Deduction cannot be deleted. Withdraw the resignation to cancel it."))

	def employee_label(self):
		return f"{self.employee_name} ({self.employee})"

	@frappe.whitelist()
	def confirm(self, deduction_amount=None, remarks=None):
		check_can_decide()
		if self.status not in (PENDING, SKIPPED):
			throw(_("This Uniform Deduction is already {0}.").format(_(self.status)))
		if deduction_amount is not None:
			self.deduction_amount = flt(deduction_amount)
		if flt(self.deduction_amount) <= 0:
			throw(_("Enter a Deduction Amount above zero to confirm."))
		if remarks:
			self.remarks = remarks
		self.payroll_date = payroll_date_for(self.employee)
		self.make_additional_salary()
		self.set_decision(CONFIRMED)
		return self.status

	@frappe.whitelist()
	def skip(self, remarks=None):
		check_can_decide()
		if self.status != PENDING:
			throw(_("Only a Uniform Deduction pending confirmation can be skipped."))
		if remarks:
			self.remarks = remarks
		self.set_decision(SKIPPED)
		return self.status

	def set_decision(self, status):
		self.status = status
		self.decided_by = frappe.session.user
		self.decided_on = now_datetime()
		self.flags.status_change = True
		self.save(ignore_permissions=True)  # check_can_decide is the permission check

	def make_additional_salary(self):
		component = ensure_component()
		record = frappe.get_doc({
			"doctype": "Additional Salary",
			"employee": self.employee,
			"company": self.company,
			"currency": self.currency,
			"salary_component": component,
			"amount": flt(self.deduction_amount),
			"payroll_date": self.payroll_date,
			"overwrite_salary_structure_amount": 0,
			"ref_doctype": self.doctype,
			"ref_docname": self.name,
		})
		record.flags.ignore_permissions = True
		record.insert()
		record.submit()
		self.salary_component = component
		self.additional_salary = record.name

	def cancel_deduction(self):
		"""Resignation withdrawn: Cancelled, and the Additional Salary cancelled."""
		if self.status == CANCELLED:
			return
		check_not_deducted(self)
		if self.additional_salary and frappe.db.get_value("Additional Salary", self.additional_salary, "docstatus") == 1:
			record = frappe.get_doc("Additional Salary", self.additional_salary)
			record.flags.ignore_permissions = True
			record.flags.ignore_links = True
			record.cancel()
		self.status = CANCELLED
		self.flags.status_change = True
		self.save(ignore_permissions=True)


def check_can_decide():
	if not set(DECIDE_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only an HR Manager can confirm or skip a uniform deduction."), frappe.PermissionError)


def check_not_deducted(doc):
	if not doc.additional_salary:
		return
	slip = frappe.db.get_value(
		"Salary Detail",
		{"additional_salary": doc.additional_salary, "parenttype": "Salary Slip", "docstatus": 1},
		"parent",
	)
	if slip:
		throw(
			_("The uniform deduction {0} was already deducted in Salary Slip {1}, so it cannot be cancelled. "
			  "Cancel the Salary Slip first.").format(get_link_to_form(DOCTYPE, doc.name), get_link_to_form("Salary Slip", slip)),
			title=_("Salary Already Processed"),
		)


def ensure_component():
	"""The "Uniform Deduction" Deduction component, created on first use."""
	if not frappe.db.exists("Salary Component", COMPONENT):
		abbr = COMPONENT_ABBR
		if frappe.db.exists("Salary Component", {"salary_component_abbr": abbr}):
			abbr = "UNIDEDN"
		component = frappe.get_doc({
			"doctype": "Salary Component",
			"salary_component": COMPONENT,
			"salary_component_abbr": abbr,
			"type": "Deduction",
			"depends_on_payment_days": 0,
			"description": "Uniforms issued within the Uniform Deduction Period of a resignation (Uniform Deduction).",
		})
		# HRMS warns "Accounts not set for Salary Component"; Accounts sets the GL account later
		muted = frappe.flags.mute_messages
		frappe.flags.mute_messages = True
		try:
			component.insert(ignore_permissions=True)
		finally:
			frappe.flags.mute_messages = muted
	return COMPONENT


def payroll_date_for(employee):
	"""Next payroll date without a processed salary slip, not after the Relieving Date."""
	from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import open_payroll_date
	from alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case import paid_slip

	emp = frappe.db.get_value("Employee", employee, ["employee_name", "relieving_date", "date_of_joining"], as_dict=True)
	date = open_payroll_date(employee, nowdate())
	if emp.relieving_date and date > getdate(emp.relieving_date):
		date = getdate(emp.relieving_date)
		slip = paid_slip(employee, date)
		if slip:
			throw(_("The final salary of {0} is already processed (Salary Slip {1}), so the deduction cannot be added.").format(
				frappe.bold(emp.employee_name), get_link_to_form("Salary Slip", slip)), title=_("Payroll Already Processed"))
	if not frappe.db.exists("Salary Structure Assignment",
	                        {"employee": employee, "docstatus": 1, "from_date": ["<=", date]}):
		throw(_("{0} has no Salary Structure Assignment on {1}, so payroll cannot deduct the amount.").format(
			frappe.bold(emp.employee_name), formatdate(date)), title=_("No Salary Structure"))
	return date


# --- rule ---------------------------------------------------------------------------------------

def get_rule():
	settings = frappe.get_cached_doc(SETTINGS)
	return frappe._dict(
		years=max(int(settings.get("uniform_deduction_period") or 0), 0),
		rule=settings.get("uniform_deduction_rule") or FULL_VALUE,
		fixed_amount=flt(settings.get("uniform_deduction_fixed_amount")),
	)


def resignation_date_of(employee):
	return employee.get("resignation_letter_date") or employee.get("relieving_date")


def uniforms_in_period(employee, resignation_date, years):
	"""Submitted uniform issues dated within `years` before the resignation date (inclusive). A reissue
	already deducted from salary (its own Additional Salary, ClickUp 14yr2e590xt) is not counted again."""
	if not (resignation_date and years):
		return []
	end = getdate(resignation_date)
	return frappe.get_all(
		"Employee Uniform Issue",
		filters={"employee": employee, "docstatus": 1, "issue_date": ["between", [add_years(end, -years), end]],
		         "additional_salary": ["is", "not set"]},
		fields=["name", "issue_date", "total_qty", "total_amount"],
		order_by="issue_date asc, name asc",
	)


def deduction_amount(rule, uniforms):
	value = sum(flt(u.total_amount) for u in uniforms)
	return value, (rule.fixed_amount if rule.rule == FIXED else value)


# --- Employee hooks -----------------------------------------------------------------------------

def open_deduction(employee):
	"""The employee's latest deduction that is not Cancelled."""
	name = frappe.db.get_value(DOCTYPE, {"employee": employee, "status": ["!=", CANCELLED]}, "name",
	                           order_by="creation desc")
	return frappe.get_doc(DOCTYPE, name) if name else None


def withdrawn(doc):
	before = doc.get_doc_before_save()
	return bool(before and any(before.get(f) for f in EXIT_FIELDS) and not any(doc.get(f) for f in EXIT_FIELDS))


def employee_validate(doc, method=None):
	"""Withdrawing the resignation is refused when the confirmed deduction is already in a salary slip."""
	if doc.is_new() or not withdrawn(doc):
		return
	existing = open_deduction(doc.name)
	if existing and existing.status == CONFIRMED:
		check_not_deducted(existing)


def employee_on_update(doc, method=None):
	before = doc.get_doc_before_save()
	if not before:
		return
	if withdrawn(doc):
		existing = open_deduction(doc.name)
		if existing:
			existing.cancel_deduction()
			frappe.msgprint(_("Resignation withdrawn: Uniform Deduction {0} is cancelled.").format(
				get_link_to_form(DOCTYPE, existing.name)), indicator="orange", alert=True)
		return
	if any(doc.get(f) and cstr(doc.get(f)) != cstr(before.get(f)) for f in EXIT_FIELDS):
		raise_deduction(doc)


def raise_deduction(employee):
	"""Pending Confirmation deduction and HR Manager notification, when uniforms fall in the period."""
	rule = get_rule()
	if not rule.years:
		return None
	resignation_date = resignation_date_of(employee)
	existing = open_deduction(employee.name)
	if existing and existing.status != PENDING:
		return None  # HR already decided
	uniforms = uniforms_in_period(employee.name, resignation_date, rule.years)
	if not uniforms:
		if existing:
			existing.cancel_deduction()
		return None

	value, amount = deduction_amount(rule, uniforms)
	request = existing or frappe.new_doc(DOCTYPE)
	request.update({
		"employee": employee.name,
		"employee_name": employee.employee_name,
		"department": employee.department,
		"company": employee.company,
		"currency": frappe.get_cached_value("Company", employee.company, "default_currency"),
		"resignation_date": resignation_date,
		"relieving_date": employee.relieving_date,
		"period_years": rule.years,
		"deduction_rule": rule.rule,
		"uniform_value": value,
		"deduction_amount": amount,
	})
	request.set("items", [
		{"employee_uniform_issue": u.name, "issue_date": u.issue_date, "total_qty": u.total_qty, "amount": u.total_amount}
		for u in uniforms
	])
	request.flags.ignore_permissions = True
	request.save()
	notify_hr_managers(request)
	if set(DECIDE_ROLES) & set(frappe.get_roles()):
		frappe.msgprint(
			_("{0} resigned within {1} year(s) of a uniform issue. Confirm or skip the uniform deduction of {2}: {3}.").format(
				frappe.bold(request.employee_label()), rule.years, fmt_money(amount, currency=request.currency),
				get_link_to_form(DOCTYPE, request.name)),
			title=_("Uniform Deduction"), indicator="orange")
	return request


def notify_hr_managers(request):
	from alantech_erp.alantech.doctype.document.document import get_hr_managers, send_notification

	amount = fmt_money(request.deduction_amount, currency=request.currency)
	subject = _("Confirm uniform deduction: {0} for {1}").format(amount, request.employee_label())
	lines = "<br>".join(
		f"&bull; {get_link_to_form('Employee Uniform Issue', row.employee_uniform_issue)} &ndash; "
		f"{formatdate(row.issue_date)} &ndash; {fmt_money(row.amount, currency=request.currency)}"
		for row in request.items
	)
	message = (
		_("{0} resigned on {1}, within {2} year(s) of these uniform issues:").format(
			request.employee_label(), formatdate(request.resignation_date), request.period_years)
		+ "<br>" + lines + "<br><br>"
		+ _("Uniform deduction ({0}): {1}.").format(_(request.deduction_rule), amount) + " "
		+ _("Open {0} to Confirm or Skip it. Nothing is deducted unless an HR Manager confirms.").format(
			get_link_to_form(DOCTYPE, request.name))
	)
	send_notification(get_hr_managers(), subject, message, request)


@frappe.whitelist()
def get_for_employee(employee):
	"""Employee form (HR): the employee's latest uniform deduction, if any."""
	if not frappe.has_permission(DOCTYPE, "read"):
		return None
	return frappe.db.get_value(
		DOCTYPE, {"employee": employee}, ["name", "status", "deduction_amount", "currency"],
		as_dict=True, order_by="creation desc",
	)
