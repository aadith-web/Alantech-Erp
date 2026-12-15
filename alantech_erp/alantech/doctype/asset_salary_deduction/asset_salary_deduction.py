# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Asset Salary Deduction (ClickUp 14yr2e58x82): recover the value of an asset an employee lost or
returned damaged, by a deduction from salary.

- Reason Damaged: created and submitted by a Receipt (Employee Asset Handover) for each Damaged row
  with "Recover From Salary" ticked (decision: automatic, not a draft), linked to the handover and its
  Asset Repair. HR can also raise one by hand for an asset the employee still holds.
- Reason Missing: HR raises it for an asset the employee did not return (the exit asset alert tells
  them about it). HR Managers are notified on submit, like the exit alert. The Custodian is not changed.
- The employee must still hold the asset (its Custodian; for a grouped asset, the quantity held),
  except for a Damaged deduction from a Receipt (the asset was just taken back).
- Amount: starts at the asset's value after depreciation (per unit x Quantity for a grouped asset),
  editable, above zero.
- Submit (HR Manager): an Additional Salary with the "Asset Recovery" Deduction component (created on
  first use), on the Payroll Date, submitted; the salary slip of that date deducts it.
- Cancel: cancels its Additional Salary; refused once a submitted Salary Slip has deducted it.
  Cancelling the Receipt cancels its deductions (same rule).
- Left / relieved employees (ClickUp 14yr2e595ga): the Left status and the Relieving Date never block
  a deduction, however long ago the employee was relieved. The Payroll Date is the final salary slip
  when it is still unprocessed, else the next unprocessed payroll date (deduction_payroll_date), and
  the Additional Salary is accepted after the Relieving Date (setup/recovery_additional_salary.py).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, cint, flt, fmt_money, formatdate, get_link_to_form, get_first_day, getdate, nowdate

COMPONENT, COMPONENT_ABBR = "Asset Recovery", "ASR"
MISSING, DAMAGED = "Missing", "Damaged"
HANDOVER = "Employee Asset Handover"


class AssetSalaryDeductionError(frappe.ValidationError):
	pass


class AssetSalaryDeduction(Document):
	def validate(self):
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import is_grouped

		asset = frappe.db.get_value("Asset", self.asset, ["asset_name", "company", "docstatus", "custodian",
		                                                  "asset_quantity", "status"], as_dict=True)
		if not asset or asset.docstatus != 1:
			throw(_("Asset {0} is not a submitted asset.").format(self.asset))
		self.asset_name = asset.asset_name
		self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		if not is_grouped(asset):
			self.qty = 1
		elif cint(self.qty) < 1:
			throw(_("Enter a Quantity of at least 1 for the grouped asset {0}.").format(self.label()))
		if asset.company != self.company:
			throw(_("Asset {0} belongs to {1}, but the employee belongs to {2}.").format(
				self.label(), asset.company, self.company))
		self.asset_value = asset_value(self.asset, self.qty)
		if self.is_new() and not flt(self.deduction_amount):
			self.deduction_amount = self.asset_value
		if flt(self.deduction_amount) <= 0:
			throw(_("The Deduction Amount must be more than zero."), title=_("Invalid Amount"))

		if self.employee_asset_handover:
			self.validate_handover()
		else:
			self.validate_custodian(asset)
		self.validate_duplicate()
		self.validate_payroll_date()

	def label(self):
		return f"{self.asset} ({self.asset_name or ''})"

	def employee_label(self):
		return self.employee_name or self.employee

	def validate_custodian(self, asset):
		"""The employee still holds the asset; a Missing deduction is only for an asset not returned."""
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import held_qty, is_grouped

		if is_grouped(asset):
			held = held_qty(self.asset).get(self.employee, 0)
			if held < cint(self.qty):
				throw(_("{0} holds {1} of asset {2}, not {3}. A salary deduction can only be raised for an asset the employee still holds.").format(
					self.employee_label(), held, self.label(), cint(self.qty)), title=_("Not the Custodian"))
			return
		if asset.custodian != self.employee:
			holder = _("no one") if not asset.custodian else (
				frappe.db.get_value("Employee", asset.custodian, "employee_name") or asset.custodian)
			throw(_("{0} is not the custodian of asset {1} (it is with {2}). A salary deduction can only be raised for an asset the employee still holds.").format(
				self.employee_label(), self.label(), holder), title=_("Not the Custodian"))

	def validate_handover(self):
		"""A deduction from a Receipt: that Receipt's Damaged row of this asset, same employee."""
		handover = frappe.db.get_value(HANDOVER, self.employee_asset_handover,
		                               ["employee", "transaction_type", "docstatus"], as_dict=True)
		row = frappe.db.get_value(f"{HANDOVER} Item", {"parent": self.employee_asset_handover, "asset": self.asset},
		                          ["condition", "asset_repair"], as_dict=True)
		if (not handover or handover.docstatus != 1 or handover.transaction_type != "Receipt"
				or handover.employee != self.employee or not row or row.condition != DAMAGED):
			throw(_("Employee Asset Handover {0} is not a submitted Receipt of {1} with asset {2} marked Damaged.").format(
				self.employee_asset_handover, self.employee_label(), self.label()))
		self.reason = DAMAGED
		self.asset_repair = self.asset_repair or row.asset_repair

	def validate_duplicate(self):
		filters = {"docstatus": ["<", 2], "name": ["!=", self.name], "asset": self.asset, "employee": self.employee}
		if self.employee_asset_handover:
			filters["employee_asset_handover"] = self.employee_asset_handover
		elif self.reason == MISSING:
			filters.update(reason=MISSING, employee_asset_handover=["is", "not set"])
		else:
			return
		others = frappe.get_all("Asset Salary Deduction", filters=filters, fields=["name", "qty"])
		if not others:
			return
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import held_qty, is_grouped_asset

		if self.reason == MISSING and not self.employee_asset_handover and is_grouped_asset(self.asset):
			held = held_qty(self.asset).get(self.employee, 0)
			if sum(cint(o.qty) for o in others) + cint(self.qty) <= held:
				return  # more units of a grouped asset went missing
		throw(_("Asset {0} already has the salary deduction {1} for {2}.").format(
			self.label(), get_link_to_form("Asset Salary Deduction", others[0].name), self.employee_label()),
			title=_("Duplicate Deduction"))

	def validate_payroll_date(self):
		from alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case import paid_slip

		# no Relieving Date limit: a Left employee's deduction is still made (ClickUp 14yr2e595ga)
		employee = frappe.db.get_value("Employee", self.employee, ["date_of_joining"], as_dict=True)
		date = getdate(self.payroll_date)
		if employee.date_of_joining and date < getdate(employee.date_of_joining):
			throw(_("The Payroll Date cannot be before the employee's Date of Joining {0}.").format(
				formatdate(employee.date_of_joining)), title=_("Invalid Payroll Date"))
		if not frappe.db.exists("Salary Structure Assignment",
		                        {"employee": self.employee, "docstatus": 1, "from_date": ["<=", date]}):
			throw(_("{0} has no Salary Structure Assignment on {1}, so payroll cannot deduct the amount.").format(
				frappe.bold(self.employee_label()), formatdate(date)), title=_("No Salary Structure"))
		paid = paid_slip(self.employee, date)
		if paid:
			throw(_("Payroll for {0} is already done (Salary Slip {1}). Pick a Payroll Date in a later payroll period.").format(
				formatdate(date), paid), title=_("Payroll Already Processed"))

	# --- submit / cancel -------------------------------------------------
	def on_submit(self):
		self.make_additional_salary()
		if self.reason == MISSING:
			self.notify_hr_managers()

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
		record.flags.ignore_permissions = True  # submitting this deduction is the permission check
		record.insert()
		record.submit()
		self.db_set({"salary_component": component, "additional_salary": record.name})

	def before_cancel(self):
		check_not_deducted(self)

	def on_cancel(self):
		# the Additional Salary is cancelled here; the Receipt row keeps its link to the cancelled deduction
		self.ignore_linked_doctypes = ("Additional Salary", HANDOVER)
		if self.additional_salary and frappe.db.get_value("Additional Salary", self.additional_salary, "docstatus") == 1:
			record = frappe.get_doc("Additional Salary", self.additional_salary)
			record.flags.ignore_permissions = True
			record.flags.ignore_links = True
			record.cancel()
		# a draft Asset Repair is deleted when its Receipt / return request is cancelled; a cancelled
		# deduction linking it would block that (the Receipt link stays)
		if self.asset_repair:
			self.db_set("asset_repair", None)

	def notify_hr_managers(self):
		from alantech_erp.alantech.doctype.document.document import get_hr_managers, send_notification

		from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import (
			render_notification,
		)

		who = f"{self.employee_name} ({self.employee})"
		amount = fmt_money(self.deduction_amount, currency=self.currency)
		units = f" &times; {cint(self.qty)}" if cint(self.qty) > 1 else ""
		subject, message = render_notification("asset_missing_deduction", {
			"who": who,
			"amount": amount,
			"asset": get_link_to_form("Asset", self.asset) + " &ndash; " + frappe.utils.escape_html(self.asset_name or ""),
			"units": units,
			"payroll_date": formatdate(self.payroll_date),
			"deduction": get_link_to_form(self.doctype, self.name),
			"remarks": frappe.utils.escape_html(self.remarks) if self.remarks else "",
		})
		send_notification(get_hr_managers(), subject, message, self)


def throw(message, title=None):
	frappe.throw(message, AssetSalaryDeductionError, title=title)


def check_not_deducted(doc):
	"""Refuse a cancel once a submitted Salary Slip has deducted the Additional Salary."""
	if not doc.additional_salary:
		return
	slip = frappe.db.get_value("Salary Detail", {"additional_salary": doc.additional_salary, "parenttype": "Salary Slip",
	                                             "docstatus": 1}, "parent")
	if slip:
		throw(_("Asset Salary Deduction {0} was already deducted in Salary Slip {1}, so it cannot be cancelled.").format(
			doc.name, get_link_to_form("Salary Slip", slip)), title=_("Salary Already Processed"))


def ensure_component():
	"""The "Asset Recovery" Deduction component, created on first use."""
	if not frappe.db.exists("Salary Component", COMPONENT):
		abbr = COMPONENT_ABBR
		if frappe.db.exists("Salary Component", {"salary_component_abbr": abbr}):
			abbr = "ASTREC"
		component = frappe.get_doc({
			"doctype": "Salary Component",
			"salary_component": COMPONENT,
			"salary_component_abbr": abbr,
			"type": "Deduction",
			"depends_on_payment_days": 0,
			"description": "Value of a missing or damaged asset recovered from salary (Asset Salary Deduction).",
		})
		# HRMS warns "Accounts not set for Salary Component ..." on save; the GL account is set up by
		# Accounts (Salary Component > Accounts), like the other deduction components, not by HR in the
		# middle of a Receipt, so the warning is not shown here
		muted = frappe.flags.mute_messages
		frappe.flags.mute_messages = True
		try:
			component.insert(ignore_permissions=True)
		finally:
			frappe.flags.mute_messages = muted
	return COMPONENT


def asset_value(asset, qty=1):
	"""Value after depreciation of the asset; per unit x qty for a grouped asset."""
	values = frappe.db.get_value("Asset", asset, ["value_after_depreciation", "net_purchase_amount", "asset_quantity"],
	                             as_dict=True)
	if not values:
		return 0
	value = values.value_after_depreciation if values.value_after_depreciation is not None else values.net_purchase_amount
	units = cint(values.asset_quantity) or 1
	if units > 1:
		return flt(flt(value) / units * (cint(qty) or 1), 2)
	return flt(value, 2)


def open_payroll_date(employee, date=None):
	"""The date, or the first day after the employee's processed salary slips covering it."""
	from alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case import paid_slip

	date = getdate(date or nowdate())
	for _i in range(24):
		slip = paid_slip(employee, date)
		if not slip:
			break
		date = add_days(frappe.db.get_value("Salary Slip", slip, "end_date"), 1)
	return date


def deduction_payroll_date(employee, date=None):
	"""Payroll date of a recovery deduction: the first unprocessed payroll date from `date`. For a
	recently relieved employee (Relieving Date in this or the previous month), the Relieving Date while
	their final salary slip is still unprocessed, so that slip takes it (ClickUp 14yr2e595dm). Otherwise
	(final slip processed, or relieved long ago) the next unprocessed payroll date: the Left status /
	Relieving Date never block the deduction, and it is never dated back to an old payroll that will
	not be run again (ClickUp 14yr2e595ga)."""
	from alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case import paid_slip

	date = open_payroll_date(employee, date)
	relieving = frappe.db.get_value("Employee", employee, "relieving_date")
	if (relieving and date > getdate(relieving) and getdate(relieving) >= get_first_day(add_months(date, -1))
			and not paid_slip(employee, getdate(relieving))):
		date = getdate(relieving)
	return date


def handover_payroll_date(handover):
	"""Payroll date of a Receipt's deduction, from the Receipt's date."""
	return deduction_payroll_date(handover.employee, handover.transaction_date)


@frappe.whitelist()
def get_payroll_date(employee):
	"""Form: the Payroll Date a deduction of this employee takes by default."""
	frappe.has_permission("Asset Salary Deduction", "create", throw=True)
	return deduction_payroll_date(employee)


def make_from_handover(handover, row, submit=True):
	"""Receipt: the deduction of a Damaged row with Recover From Salary ticked."""
	doc = frappe.get_doc({
		"doctype": "Asset Salary Deduction",
		"employee": handover.employee,
		"company": handover.company,
		"reason": DAMAGED,
		"payroll_date": handover_payroll_date(handover),
		"asset": row.asset,
		"qty": cint(row.qty) or 1,
		"deduction_amount": flt(row.deduction_amount),
		"employee_asset_handover": handover.name,
		"asset_repair": row.asset_repair,
		"remarks": (row.issue_description or "").strip(),
	})
	doc.flags.ignore_permissions = True  # submitting the Receipt is the permission check
	doc.insert()
	if submit:
		doc.submit()
	return doc


@frappe.whitelist()
def get_asset_details(asset, employee=None, qty=1):
	"""For the form as soon as the asset is picked: name, value and the quantity the employee holds."""
	from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import (
		available_qty, check_handover_access, is_grouped_asset,
	)

	check_handover_access()
	if not frappe.db.exists("Asset", asset):
		return {}
	grouped = is_grouped_asset(asset)
	qty = (cint(qty) or 1) if grouped else 1
	return {
		"asset_name": frappe.db.get_value("Asset", asset, "asset_name"),
		"grouped": grouped,
		"qty": qty,
		"held_qty": available_qty(asset, "Receipt", employee) if employee else 0,
		"asset_value": asset_value(asset, qty),
	}
