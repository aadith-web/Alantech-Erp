

"""Employee Uniform Issue: a record of uniform items issued to an employee.

On submit a Material Issue Stock Entry takes the items out of the source warehouse and books them
to the Uniform Expense Account (debit expense, credit the warehouse's stock account); cancelling
this document cancels that Stock Entry. A non-blocking warning shows when an item was already issued to the employee within the
Re-issue Warning Days of Uniform Issue Settings. The register report is a separate subtask.

Source (ClickUp 14yr2e590xt): Regular (the yearly issue), Reissue Request (made from an Approved
Uniform Reissue Request, which becomes Issued on submit and Approved again on cancel) or Direct (an HR
reissue without a request). A reissue needs a Reason and Reason in Detail; whether it is deducted from
salary is worked out on save (uniform_reissue_request.reissue_deduction) and, on submit, an Additional
Salary ("Uniform Deduction") is made for the amount and cancelled with this document.

ClickUp 14yr2e595ga: no issue until the employee's payroll fields and Salary Structure Assignment are in
place ("Cannot issue - Payroll / Salary Structure not completed", setup/issue_payroll_check.py).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, get_link_to_form, getdate, nowtime
from frappe.utils.nestedset import get_descendants_of
from erpnext.stock.stock_ledger import get_previous_sle

from alantech_erp.alantech.doctype.uniform_issue_settings.uniform_issue_settings import (
	get_uniform_defaults,
)
from alantech_erp.setup.issue_payroll_check import check_payroll_completed
from alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request import (
	FROM_REQUEST,
	REGULAR,
	check_change_reason,
	is_hr,
	on_issue_cancel,
	on_issue_submit,
	reissue_deduction,
	validate_reason,
)

ISSUE_DOCTYPE = "Employee Uniform Issue"


class EmployeeUniformIssue(Document):
	def _validate_links(self):
		# Amend copies no_copy fields too, so an amended draft arrives with the cancelled
		# original's Stock Entry. Link validation runs before every hook, so clear it here:
		# a draft never has a Stock Entry (a new one is made on submit).
		if self.docstatus == 0:
			self.stock_entry = None
			self.additional_salary = None
		super()._validate_links()

	def before_validate(self):
		self.set_defaults()

	def validate(self):
		self.validate_employee()
		self.validate_warehouse()
		self.validate_items()
		self.set_rates_and_amounts()
		self.calculate_totals()
		self.validate_reissue()
		self.validate_stock_availability()
		if self.source == REGULAR:
			self.warn_recent_reissue()

	def before_submit(self):
		# checked before anything is posted, so a missing account never leaves a half-done submit
		self.get_accounting_defaults()

	def on_submit(self):
		self.make_stock_entry()
		self.make_reissue_deduction()
		on_issue_submit(self)

	def on_cancel(self):
		# the Stock Entry / Additional Salary made on submit are cancelled below, so they must not block this cancel
		self.ignore_linked_doctypes = ("Stock Entry", "Additional Salary")
		self.cancel_reissue_deduction()
		self.cancel_stock_entry()
		on_issue_cancel(self)

	def set_defaults(self):
		if not self.company:
			self.company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
				"Global Defaults", "default_company"
			)
		if not self.source_warehouse:
			self.source_warehouse = get_uniform_defaults(company=self.company).default_source_warehouse
		self.source = self.source or REGULAR

	def validate_employee(self):
		emp = get_employee_details(self.employee, _check_permission=False)
		if emp.status != "Active":
			frappe.throw(
				_("Employee {0} is {1}. Uniforms can only be issued to Active employees.").format(
					frappe.bold(self.employee), frappe.bold(_(emp.status or "not found"))
				)
			)
		# a uniform may be deducted from salary later, so payroll must be set up first (ClickUp 14yr2e595ga)
		check_payroll_completed(self.employee, self.issue_date)
		# set here, not by fetch_from: Stock roles may only select employees, not read them
		self.employee_name = emp.employee_name
		self.department = emp.department
		self.designation = emp.designation

	def validate_warehouse(self):
		if not self.source_warehouse:
			return
		wh = frappe.db.get_value(
			"Warehouse", self.source_warehouse, ["company", "disabled", "is_group"], as_dict=True
		)
		name = frappe.bold(self.source_warehouse)
		if wh.disabled:
			frappe.throw(_("Warehouse {0} is disabled.").format(name))
		if wh.is_group:
			frappe.throw(_("Warehouse {0} is a group warehouse. Select a leaf warehouse.").format(name))
		if wh.company != self.company:
			frappe.throw(_("Warehouse {0} does not belong to company {1}.").format(name, frappe.bold(self.company)))

	def validate_items(self):
		if not self.items:
			frappe.throw(_("Add at least one item."))

		# Uniform items = Uniform Item Group (and its child groups) in Uniform Issue Settings.
		# If no group is configured, any stock item is allowed.
		group = get_uniform_defaults(company=self.company).uniform_item_group
		uniform_groups = {group, *get_descendants_of("Item Group", group, ignore_permissions=True)} if group else None

		for row in self.items:
			if flt(row.qty) <= 0:
				frappe.throw(_("Row #{0}: Qty must be greater than 0.").format(row.idx))
			item = frappe.db.get_value(
				"Item", row.item_code, ["disabled", "is_stock_item", "item_group"], as_dict=True
			)
			if item.disabled:
				frappe.throw(_("Row #{0}: Item {1} is disabled.").format(row.idx, frappe.bold(row.item_code)))
			if not item.is_stock_item:
				frappe.throw(_("Row #{0}: Item {1} is not a stock item.").format(row.idx, frappe.bold(row.item_code)))
			if uniform_groups and item.item_group not in uniform_groups:
				frappe.throw(
					_("Row #{0}: Item {1} is not a uniform item. It must belong to Item Group {2}.").format(
						row.idx, frappe.bold(row.item_code), frappe.bold(group)
					)
				)

	def set_rates_and_amounts(self):
		"""Rate and Amount are read-only, so always recompute them here."""
		for row in self.items:
			details = get_item_details(row.item_code, self.source_warehouse, _check_permission=False)
			row.item_name = details.item_name
			row.uom = details.uom
			row.rate = details.rate
			row.amount = flt(row.qty) * flt(row.rate)

	def validate_stock_availability(self):
		"""Enough stock in the source warehouse on the issue date, counting repeated items together."""
		if not self.source_warehouse:
			frappe.throw(
				_("Source Warehouse is required to check stock. Set it here or in Uniform Issue Settings.")
			)

		required = {}
		for row in self.items:
			required[row.item_code] = required.get(row.item_code, 0) + flt(row.qty)

		shortages = []
		for item_code, qty in required.items():
			available = flt(get_stock_balance(item_code, self.source_warehouse, self.issue_date))
			if available < qty:
				shortages.append(
					_("Item {0}: required {1}, available {2}").format(
						frappe.bold(item_code), flt(qty), flt(available)
					)
				)

		if shortages:
			# business rule 3 of the reissue (ClickUp 14yr2e590xt): "Stock not available"
			frappe.throw(
				_("Stock not available. Insufficient stock in warehouse {0} on {1}:").format(
					frappe.bold(self.source_warehouse), frappe.format(self.issue_date, "Date")
				)
				+ "<br>"
				+ "<br>".join(shortages),
				title=_("Stock not available"),
			)

	def warn_recent_reissue(self):
		"""Non-blocking: list submitted issues of the same item to the same employee dated within
		Re-issue Warning Days before (or on) this issue date. 0 days disables the check."""
		days = get_uniform_defaults().reissue_warning_days
		if not days or not self.employee or not self.issue_date:
			return

		item_codes = {row.item_code for row in self.items if row.item_code}
		if not item_codes:
			return

		issue = frappe.qb.DocType("Employee Uniform Issue")
		item = frappe.qb.DocType("Employee Uniform Issue Item")
		previous = (
			frappe.qb.from_(issue)
			.join(item)
			.on(item.parent == issue.name)
			.select(item.item_code, issue.name, issue.issue_date)
			.distinct()
			.where(
				(issue.docstatus == 1)
				& (issue.employee == self.employee)
				& (issue.name != self.name)
				& (item.parenttype == "Employee Uniform Issue")
				& (item.item_code.isin(list(item_codes)))
				& (issue.issue_date.between(getdate(add_days(self.issue_date, -days)), getdate(self.issue_date)))
			)
			.orderby(item.item_code)
			.orderby(issue.issue_date, order=frappe.qb.desc)
			.run(as_dict=True)
		)
		if not previous:
			return

		lines = [
			_("Item {0} was issued on {1} in {2}").format(
				frappe.bold(row.item_code),
				frappe.format(row.issue_date, "Date"),
				get_link_to_form("Employee Uniform Issue", row.name),
			)
			for row in previous
		]
		frappe.msgprint(
			_("{0} already received these items in the last {1} days:").format(
				frappe.bold(self.employee_name or self.employee), days
			)
			+ "<br>"
			+ "<br>".join(lines),
			title=_("Recent Uniform Issue"),
			indicator="orange",
		)

	# --- Reissue (ClickUp 14yr2e590xt) ------------------------------------
	def validate_reissue(self):
		"""Reissue Request / Direct: the request is Approved and matches, a reason is given, and the
		salary deduction is worked out. Regular: no deduction."""
		if self.source == REGULAR:
			self.uniform_reissue_request = None
			self.deduction_set_manually = 0
			self.set_deduction(frappe._dict(applicable=0, amount=0, basis=None, last_issue_date=None,
			                                days_since_last_issue=None))
			return
		if self.source == FROM_REQUEST:
			self.validate_reissue_request()
		else:
			self.uniform_reissue_request = None
		validate_reason(self.reissue_reason, self.reason_detail)

		joined = frappe.db.get_value("Employee", self.employee, "date_of_joining")
		self.set_deduction(reissue_deduction(
			self.employee, [(row.item_code, flt(row.amount)) for row in self.items], self.issue_date, joined,
			exclude_issue=None if self.is_new() else self.name, manual=self.manual_deduction(),
			reason=self.deduction_change_reason,
		))
		check_change_reason(self)

	def manual_deduction(self):
		"""HR's own Salary Deduction Applicable (0/1) on this issue, else the one HR set on its request,
		else None (automatic). Only HR may set it: anyone else's change is ignored."""
		if self.deduction_set_manually and is_hr():
			return 1 if self.salary_deduction_applicable else 0
		if self.source == FROM_REQUEST and self.uniform_reissue_request:
			req = frappe.db.get_value("Uniform Reissue Request", self.uniform_reissue_request,
			                          ["deduction_set_manually", "salary_deduction_applicable", "deduction_change_reason"],
			                          as_dict=True)
			if req and req.deduction_set_manually:
				self.deduction_set_manually = 1
				self.deduction_change_reason = req.deduction_change_reason
				return 1 if req.salary_deduction_applicable else 0
		self.deduction_set_manually = 0
		return None

	def validate_reissue_request(self):
		if not self.uniform_reissue_request:
			frappe.throw(_("Select the Uniform Reissue Request this uniform is issued against."))
		req = frappe.db.get_value(
			"Uniform Reissue Request", self.uniform_reissue_request,
			["employee", "status", "uniform_item", "reason", "reason_detail", "employee_uniform_issue"], as_dict=True,
		)
		link = get_link_to_form("Uniform Reissue Request", self.uniform_reissue_request)
		if not req:
			frappe.throw(_("Uniform Reissue Request {0} does not exist.").format(frappe.bold(self.uniform_reissue_request)))
		if req.employee != self.employee:
			frappe.throw(_("Uniform Reissue Request {0} is for employee {1}, not {2}.").format(
				link, frappe.bold(req.employee), frappe.bold(self.employee)))
		if req.status != "Approved" and req.employee_uniform_issue != self.name:
			frappe.throw(_("Uniform Reissue Request {0} is {1}. Only an Approved request can be issued.").format(
				link, frappe.bold(_(req.status))), title=_("Request Not Approved"))
		other = frappe.db.get_value(ISSUE_DOCTYPE, {"uniform_reissue_request": self.uniform_reissue_request,
		                                            "docstatus": 1, "name": ["!=", self.name or ""]}, "name")
		if other:
			frappe.throw(_("Uniform Reissue Request {0} was already issued in {1}.").format(
				link, get_link_to_form(ISSUE_DOCTYPE, other)))
		wrong = [row.item_code for row in self.items if row.item_code != req.uniform_item]
		if wrong:
			frappe.throw(_("Uniform Reissue Request {0} is for item {1} only. Remove {2}.").format(
				link, frappe.bold(req.uniform_item), ", ".join(frappe.bold(c) for c in sorted(set(wrong)))))
		# the reason is the request's, as the employee gave it
		self.reissue_reason = req.reason
		self.reason_detail = req.reason_detail

	def set_deduction(self, result):
		self.last_issue_date = result.last_issue_date
		self.days_since_last_issue = result.days_since_last_issue
		self.salary_deduction_applicable = result.applicable
		self.deduction_amount = result.amount
		self.deduction_basis = result.basis
		self.deduction_set_manually = result.get("overridden") or 0

	def make_reissue_deduction(self):
		"""Additional Salary ("Uniform Deduction" Deduction component) for a deducted reissue, on the
		next open payroll date."""
		if not (self.salary_deduction_applicable and flt(self.deduction_amount) > 0):
			return
		from alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction import ensure_component, payroll_date_for

		record = frappe.get_doc({
			"doctype": "Additional Salary",
			"employee": self.employee,
			"company": self.company,
			"currency": frappe.get_cached_value("Company", self.company, "default_currency"),
			"salary_component": ensure_component(),
			"amount": flt(self.deduction_amount),
			"payroll_date": payroll_date_for(self.employee),
			"overwrite_salary_structure_amount": 0,
			"ref_doctype": self.doctype,
			"ref_docname": self.name,
		})
		# the store may not have rights on Additional Salary; this document is the permission check
		record.flags.ignore_permissions = True
		record.insert()
		record.submit()
		self.db_set("additional_salary", record.name)

	def cancel_reissue_deduction(self):
		if not self.additional_salary or frappe.db.get_value("Additional Salary", self.additional_salary, "docstatus") != 1:
			return
		slip = frappe.db.get_value(
			"Salary Detail",
			{"additional_salary": self.additional_salary, "parenttype": "Salary Slip", "docstatus": 1}, "parent",
		)
		if slip:
			frappe.throw(
				_("The reissue deduction {0} was already deducted in Salary Slip {1}, so this issue cannot be cancelled. "
				  "Cancel the Salary Slip first.").format(
					get_link_to_form("Additional Salary", self.additional_salary), get_link_to_form("Salary Slip", slip)),
				title=_("Salary Already Processed"),
			)
		record = frappe.get_doc("Additional Salary", self.additional_salary)
		record.flags.ignore_permissions = True
		record.flags.ignore_links = True
		record.cancel()

	# --- Stock Entry -------------------------------------------------------
	def get_accounting_defaults(self):
		"""Uniform Expense Account (required) and cost center from Uniform Issue Settings,
		cost center falling back to the company's default."""
		defaults = get_uniform_defaults(company=self.company)
		if not defaults.uniform_expense_account:
			frappe.throw(
				_("Set the Uniform Expense Account of company {0} in {1} before submitting.").format(
					frappe.bold(self.company), get_link_to_form("Uniform Issue Settings", "Uniform Issue Settings")
				),
				title=_("Uniform Expense Account Missing"),
			)
		cost_center = defaults.default_cost_center or frappe.get_cached_value("Company", self.company, "cost_center")
		return defaults.uniform_expense_account, cost_center

	def make_stock_entry(self):
		expense_account, cost_center = self.get_accounting_defaults()
		entry = frappe.new_doc("Stock Entry")
		entry.update(
			{
				"stock_entry_type": "Material Issue",
				"company": self.company,
				"posting_date": self.issue_date,
				"posting_time": nowtime(),
				"set_posting_time": 1,
				"from_warehouse": self.source_warehouse,
				"remarks": _("Uniform issued to {0} ({1}) against Employee Uniform Issue {2}.").format(
					self.employee_name, self.employee, self.name
				)
				+ (f"\n{self.remarks}" if self.remarks else ""),
				"alt_employee": self.employee,
				"alt_employee_uniform_issue": self.name,
			}
		)
		for row in self.items:
			entry.append(
				"items",
				{
					"item_code": row.item_code,
					"qty": row.qty,
					"uom": row.uom,
					"stock_uom": row.uom,
					"conversion_factor": 1,
					"s_warehouse": self.source_warehouse,
					"expense_account": expense_account,
					"cost_center": cost_center,
				},
			)
		# HR may not have rights on Stock Entry; this document is the permission check
		entry.flags.ignore_permissions = True
		entry.insert()
		entry.submit()
		self.db_set("stock_entry", entry.name)

	def cancel_stock_entry(self):
		if self.stock_entry and frappe.db.get_value("Stock Entry", self.stock_entry, "docstatus") == 1:
			entry = frappe.get_doc("Stock Entry", self.stock_entry)
			entry.flags.ignore_permissions = True
			entry.flags.ignore_links = True
			entry.flags.alt_cancel_from_uniform_issue = True  # see stock_entry_before_cancel
			entry.cancel()  # reverses the stock ledger and GL entries

	def calculate_totals(self):
		self.total_qty = sum(flt(row.qty) for row in self.items)
		self.total_amount = sum(flt(row.amount) for row in self.items)


def stock_entry_before_cancel(doc, method=None):
	"""Stock Entry.before_cancel (hooks.py): a Stock Entry made by a submitted Employee Uniform Issue
	is cancelled through that document only, so the issue never shows uniforms that were put back."""
	issue = doc.get("alt_employee_uniform_issue")
	if not issue or doc.flags.alt_cancel_from_uniform_issue:
		return
	if frappe.db.get_value("Employee Uniform Issue", issue, "docstatus") == 1:
		frappe.throw(
			_("Stock Entry {0} was created by Employee Uniform Issue {1}. Cancel {1} instead; it cancels this Stock Entry too.").format(
				frappe.bold(doc.name), get_link_to_form("Employee Uniform Issue", issue)
			),
			title=_("Cancel the Uniform Issue"),
		)


def get_stock_balance(item_code, warehouse, posting_date):
	"""Qty of the item in the warehouse at the posting date (and the current time), as erpnext's
	get_stock_balance works it out. Not that function itself: it requires read access to Item, which
	HR User / HR Manager do not have. Access to the uniform issue is the permission check here, as it
	is for the Stock Entry made on submit."""
	last_entry = get_previous_sle(
		{"item_code": item_code, "warehouse": warehouse, "posting_date": posting_date, "posting_time": nowtime()}
	)
	return flt(last_entry.qty_after_transaction) if last_entry else 0.0


@frappe.whitelist()
def get_employee_details(employee, _check_permission=True):
	"""Name, department, designation and status of an employee, for the form.

	Stock User / Stock Manager can only select employees (no read on Employee), so the form gets
	these through here instead of fetch_from; anyone who can make a uniform issue may call it.
	"""
	if _check_permission:
		frappe.has_permission("Employee Uniform Issue", "create", throw=True)

	emp = frappe.db.get_value(
		"Employee", employee, ["employee_name", "department", "designation", "status"], as_dict=True
	)
	return emp or frappe._dict()


@frappe.whitelist()
def get_employee_uniforms(employee):
	"""Employee profile, Uniform section: the submitted uniform issues of this employee, newest first.

	Each row has the issue's date, source, pieces and its items (name, size, qty). Amounts are left out.
	"""
	frappe.has_permission("Employee", "read", doc=employee, throw=True)
	issues = frappe.get_all(
		ISSUE_DOCTYPE,
		filters={"employee": employee, "docstatus": 1},
		fields=["name", "issue_date", "source", "total_qty"],
		order_by="issue_date desc, creation desc",
	)
	if not issues:
		return []

	items = frappe.get_all(
		"Employee Uniform Issue Item",
		filters={"parenttype": ISSUE_DOCTYPE, "parent": ["in", [i.name for i in issues]]},
		fields=["parent", "item_name", "size", "qty"],
		order_by="idx",
	)
	by_issue = {}
	for row in items:
		by_issue.setdefault(row.parent, []).append(row)
	for issue in issues:
		issue.items = by_issue.get(issue.name, [])
	return issues


@frappe.whitelist()
def get_item_details(item_code, warehouse=None, _check_permission=True):
	"""Item name, stock UOM and valuation rate for an item.

	Rate is the valuation rate in the source warehouse (Bin), falling back to the Item's valuation rate, then 0.
	"""
	if _check_permission:
		frappe.has_permission("Employee Uniform Issue", "create", throw=True)

	item = frappe.db.get_value("Item", item_code, ["item_name", "stock_uom", "valuation_rate"], as_dict=True)
	if not item:
		frappe.throw(_("Item {0} does not exist.").format(frappe.bold(item_code)))

	rate = 0
	if warehouse:
		rate = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "valuation_rate")
	if not flt(rate):
		rate = item.valuation_rate

	return frappe._dict(item_name=item.item_name, uom=item.stock_uom, rate=flt(rate))