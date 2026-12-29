# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Uniform Reissue Request (ClickUp 14yr2e590xt): a new uniform item when the one issued is damaged.

Flow 1, employee request: the employee (or HR for them) fills Employee, Uniform Item, Reason and Reason
in Detail and sends it for approval (Draft -> Pending; HR Managers are notified). HR approves or
rejects it (Pending -> Approved / Rejected; the employee is notified). Only an Approved request can be
issued: the store opens "Issue Uniform", which makes an Employee Uniform Issue with Source "Reissue
Request"; submitting it posts the Stock Entry (stock ledger + register) and sets the request to
Issued. Cancelling that issue puts the request back to Approved.

The employee also raises it from their profile (Uniform > Request Uniform, request_uniform below), which
creates the request and sends it for approval in one step.

Flow 2, HR direct issue: an Employee Uniform Issue with Source "Direct" (no request). Reason and
Reason in Detail are mandatory there too (employee_uniform_issue.py).

Deduction (both flows, reissue_deduction below, Uniform Issue Settings > Uniform Reissue Deduction):
- service below Minimum Service for Reissue (default 12 months): always deducted, by its own rule
  (Full Uniform Value or Fixed Amount);
- otherwise: deducted when the employee's last uniform issue (any item) is less than Reissue Deduction
  Days (default 365) before; not deducted at or beyond that.
The request shows it as an estimate; the issue works it out again on its own date and, on submit,
creates an Additional Salary ("Uniform Deduction" component) for the amount.
HR (HR User / HR Manager) may switch Salary Deduction Applicable by hand on the request or the issue
(deduction_set_manually); a Deduction Change Reason is then mandatory, and the choice and reason are
kept and carried from the request to its issue. Switched back to the automatic value, the override and
its reason are cleared. Anyone else's
change is ignored and the automatic value is kept.

Access: HR (HR User / HR Manager) see and edit all requests and decide them. An employee sees only
their own and edits them only while Draft. Whoever can create an Employee Uniform Issue (store) also
sees Approved and Issued requests.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, cint, date_diff, flt, formatdate, get_link_to_form, getdate, now_datetime, nowdate
from frappe.utils.nestedset import get_descendants_of

DOCTYPE = "Uniform Reissue Request"
ISSUE = "Employee Uniform Issue"
SETTINGS = "Uniform Issue Settings"
DRAFT, PENDING, APPROVED, REJECTED, ISSUED = "Draft", "Pending", "Approved", "Rejected", "Issued"
REASONS = ("Damage", "Lost", "Size Issue", "Stain", "Torn", "Other")
# Employee Uniform Issue > Source
REGULAR, FROM_REQUEST, DIRECT = "Regular", "Reissue Request", "Direct"
FULL_VALUE, FIXED = "Full Uniform Value", "Fixed Amount"
HR_ROLES = {"HR User", "HR Manager", "System Manager"}
# a store user (can create a uniform issue) sees requests in these states
STORE_STATUSES = (APPROVED, ISSUED)


class UniformReissueError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, UniformReissueError, title=title or _("Uniform Reissue Request"))


class UniformReissueRequest(Document):
	def validate(self):
		self.validate_status()
		validate_reason(self.reason, self.reason_detail)
		self.set_employee_details()
		self.validate_item()
		self.set_deduction_estimate()

	def on_trash(self):
		if self.status == ISSUED:
			throw(_("An issued request cannot be deleted. Cancel its Employee Uniform Issue first."))
		if self.status != DRAFT and not is_hr():
			throw(_("Only a Draft request can be deleted."))

	def validate_status(self):
		if self.is_new():
			if not self.flags.status_change:
				self.status = DRAFT
			return
		before = self.get_doc_before_save()
		if not before or self.flags.status_change:
			return
		if before.status != self.status:
			throw(_("Use the buttons on the request to change its status."))
		if self.status == DRAFT:
			return
		if self.status == PENDING and is_hr():
			return  # HR may correct a request before deciding it
		throw(_("A {0} request cannot be changed.").format(_(self.status)))

	def set_employee_details(self):
		emp = frappe.db.get_value(
			"Employee", self.employee,
			["employee_name", "department", "designation", "company", "status", "date_of_joining"], as_dict=True,
		)
		if not emp:
			throw(_("Employee {0} does not exist.").format(frappe.bold(self.employee)))
		if emp.status != "Active" and self.status in (DRAFT, PENDING):
			throw(_("Employee {0} is {1}. A uniform can only be reissued to an Active employee.").format(
				frappe.bold(self.employee), frappe.bold(_(emp.status))))
		# set here, not by fetch_from: the details stay right whoever fills the form
		self.update({
			"employee_name": emp.employee_name, "department": emp.department, "designation": emp.designation,
			"company": emp.company, "date_of_joining": emp.date_of_joining,
		})

	def validate_item(self):
		if flt(self.qty) <= 0:
			throw(_("Qty must be greater than 0."))
		item = frappe.db.get_value("Item", self.uniform_item, ["item_name", "disabled", "is_stock_item", "item_group"],
		                           as_dict=True)
		if not item:
			throw(_("Item {0} does not exist.").format(frappe.bold(self.uniform_item)))
		if item.disabled or not item.is_stock_item:
			throw(_("Item {0} is disabled or not a stock item.").format(frappe.bold(self.uniform_item)))
		groups, group = uniform_item_groups()
		if groups and item.item_group not in groups:
			throw(_("Item {0} is not a uniform item. It must belong to Item Group {1}.").format(
				frappe.bold(self.uniform_item), frappe.bold(group)))
		self.item_name = item.item_name

	def set_deduction_estimate(self):
		"""Last issue of the item and whether a reissue today would be deducted (an estimate: the
		Employee Uniform Issue works it out again on its own date)."""
		if self.status not in (DRAFT, PENDING, APPROVED):
			return
		self.update(deduction_estimate(self.employee, self.uniform_item, self.qty, self.request_date,
		                               self.company, self.date_of_joining, manual=self.manual_deduction(),
		                               reason=self.deduction_change_reason))
		check_change_reason(self)

	def manual_deduction(self):
		"""HR's own Salary Deduction Applicable (0/1), or None for the automatic value."""
		if not self.deduction_set_manually:
			return None
		if is_hr():
			return 1 if self.salary_deduction_applicable else 0
		before = self.get_doc_before_save()
		if before and before.deduction_set_manually:
			# kept as HR set it; the employee cannot change it
			self.salary_deduction_applicable = before.salary_deduction_applicable
			self.deduction_change_reason = before.deduction_change_reason
			return 1 if before.salary_deduction_applicable else 0
		self.deduction_set_manually = 0
		return None

	# --- actions --------------------------------------------------------------------------------
	@frappe.whitelist()
	def send_for_approval(self):
		self.check_permission("write")
		# the stored status, not only the one the form sent: a decided request is never sent again
		if self.status != DRAFT or frappe.db.get_value(DOCTYPE, self.name, "status") != DRAFT:
			throw(_("Only a Draft request can be sent for approval."))
		self.set_status(PENDING)
		from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import (
			render_notification,
		)

		subject, message = render_notification("uniform_reissue_request", {
			"employee": self.employee_label(),
			"item": self.item_label(),
			"qty": f"{flt(self.qty):g}",
			"reason": _(self.reason),
			"reason_detail": frappe.utils.escape_html(self.reason_detail or ""),
			"link": get_link_to_form(DOCTYPE, self.name),
		})
		notify(get_hr_users(), subject, self, message)
		return self.status

	@frappe.whitelist()
	def approve(self):
		self.check_can_decide()
		self.set_status(APPROVED, approved_by=frappe.session.user, approved_on=now_datetime(), rejection_reason=None)
		from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import (
			render_notification,
		)

		subject, message = render_notification("uniform_reissue_approved", {
			"item": self.item_label(),
			"link": get_link_to_form(DOCTYPE, self.name),
		})
		notify(self.employee_users(), subject, self, message)
		return self.status

	@frappe.whitelist()
	def reject(self, rejection_reason=None):
		self.check_can_decide()
		if not (rejection_reason or "").strip():
			throw(_("Enter the reason for rejecting the request."))
		self.set_status(REJECTED, approved_by=frappe.session.user, approved_on=now_datetime(),
		                rejection_reason=rejection_reason.strip())
		from alantech_erp.alantech.doctype.notification_email_template.notification_email_template import (
			render_notification,
		)

		subject, message = render_notification("uniform_reissue_rejected", {
			"item": self.item_label(),
			"link": get_link_to_form(DOCTYPE, self.name),
			"reason": self.rejection_reason,
		})
		notify(self.employee_users(), subject, self, message)
		return self.status

	def check_can_decide(self):
		if not is_hr():
			frappe.throw(_("Only HR can approve or reject a uniform reissue request."), frappe.PermissionError)
		if self.status != PENDING:
			throw(_("Only a Pending request can be approved or rejected. This one is {0}.").format(_(self.status)))
		if frappe.session.user != "Administrator" and frappe.session.user in self.employee_users():
			throw(_("You cannot approve or reject your own uniform reissue request."))

	def set_status(self, status, **values):
		self.update({"status": status, **values})
		self.flags.status_change = True
		try:
			self.save(ignore_permissions=True)  # the action checked the permission
		finally:
			self.flags.status_change = False

	def employee_label(self):
		return f"{self.employee_name} ({self.employee})"

	def item_label(self):
		return self.item_name or self.uniform_item

	def employee_users(self):
		user = frappe.db.get_value("Employee", self.employee, "user_id")
		return [user] if user else []


def validate_reason(reason, reason_detail):
	"""Business rule 1: no save without a reason (request, and a reissue on Employee Uniform Issue)."""
	if not reason:
		throw(_("Reason is mandatory"), title=_("Reason Missing"))
	if reason not in REASONS:
		throw(_("Reason must be one of: {0}.").format(", ".join(_(r) for r in REASONS)))
	if not (reason_detail or "").strip():
		throw(_("Reason in Detail is mandatory"), title=_("Reason Missing"))


def uniform_item_groups():
	"""(groups, group): the Uniform Item Group of the settings and its children, or (None, None)
	when none is set (then any stock item is a uniform item, as on Employee Uniform Issue)."""
	group = frappe.db.get_single_value(SETTINGS, "uniform_item_group")
	if not group:
		return None, None
	return {group, *get_descendants_of("Item Group", group, ignore_permissions=True)}, group


# --- deduction rule ---------------------------------------------------------------------------------

def deduction_estimate(employee, uniform_item=None, qty=1, request_date=None, company=None, date_of_joining=None,
                       manual=None, reason=None):
	"""Request fields: the employee's last uniform issue and whether a reissue on the request date is
	deducted. The amount needs the item; the Yes / No needs only the employee."""
	from alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue import get_item_details
	from alantech_erp.alantech.doctype.uniform_issue_settings.uniform_issue_settings import get_uniform_defaults

	if not (company and date_of_joining):
		emp = frappe.db.get_value("Employee", employee, ["company", "date_of_joining"], as_dict=True) or frappe._dict()
		company, date_of_joining = company or emp.company, date_of_joining or emp.date_of_joining
	warehouse = get_uniform_defaults(company=company).default_source_warehouse
	rate = get_item_details(uniform_item, warehouse, _check_permission=False).rate if uniform_item else 0
	result = reissue_deduction(employee, [(uniform_item, flt(qty) * flt(rate))], request_date or nowdate(),
	                           date_of_joining, manual=manual, reason=reason)
	return {
		"deduction_set_manually": result.overridden,
		"last_issue_date": result.last_issue_date,
		"last_uniform_issue": result.last_uniform_issue,
		"days_since_last_issue": result.days_since_last_issue,
		"salary_deduction_applicable": result.applicable,
		"estimated_deduction": result.amount,
		"deduction_basis": result.basis,
	}


@frappe.whitelist()
def get_deduction_estimate(employee, uniform_item=None, qty=1, request_date=None, manual=None, reason=None):
	"""The form: the deduction fields as soon as the employee is known (before save). manual (0/1) is
	HR's own choice; it is used only for HR."""
	doc = frappe.new_doc(DOCTYPE)
	doc.employee = employee
	if not frappe.has_permission(DOCTYPE, "create", doc):
		frappe.throw(_("Not permitted to request a uniform reissue for {0}.").format(frappe.bold(employee)),
		             frappe.PermissionError)
	if not is_hr():
		return {}  # the deduction is HR's: employees do not see it (permlevel 1 fields)
	if not (employee and frappe.db.exists("Employee", employee)):
		return {}
	if uniform_item and not frappe.db.exists("Item", uniform_item):
		uniform_item = None
	manual = cint(manual) if manual not in (None, "", "null") and is_hr() else None
	return deduction_estimate(employee, uniform_item, qty, request_date, manual=manual, reason=reason)

def get_reissue_rule():
	settings = frappe.get_cached_doc(SETTINGS)
	return frappe._dict(
		days=max(cint(settings.get("reissue_deduction_days")), 0),
		service_months=max(cint(settings.get("reissue_min_service_months")), 0),
		service_rule=settings.get("reissue_service_deduction_rule") or FULL_VALUE,
		fixed_amount=flt(settings.get("reissue_service_fixed_amount")),
	)


def last_issue(employee, on_date, exclude_issue=None):
	"""The employee's latest submitted Employee Uniform Issue (any item, any source) dated on or
	before on_date, or None."""
	if not employee:
		return None
	filters = {"employee": employee, "docstatus": 1, "issue_date": ["<=", getdate(on_date)]}
	if exclude_issue:
		filters["name"] = ["!=", exclude_issue]
	rows = frappe.get_all(ISSUE, filters=filters, fields=["name", "issue_date"],
	                      order_by="issue_date desc, creation desc", limit=1)
	return rows[0] if rows else None


def check_change_reason(doc):
	"""HR changed the automatic deduction: the reason is mandatory. Back on automatic: no reason kept."""
	if not doc.deduction_set_manually:
		doc.deduction_change_reason = None
	elif not (doc.deduction_change_reason or "").strip():
		throw(_("Salary Deduction Applicable was changed from the automatic value. Enter the Deduction Change Reason."),
		      title=_("Reason Missing"))


def reissue_deduction(employee, rows, on_date, date_of_joining=None, exclude_issue=None, manual=None, reason=None):
	"""Whether a reissue is deducted from salary, and how much.

	rows: [(item_code, value of the reissued qty)]. Returns last_issue_date / last_uniform_issue /
	days_since_last_issue (the employee's latest earlier uniform issue), applicable (0/1), amount and
	basis (why, for the form). manual (0/1): HR's own choice, kept over the rules (amount: full value).
	"""
	result = auto_reissue_deduction(employee, rows, on_date, date_of_joining, exclude_issue)
	result.overridden = 0
	if manual is None or bool(manual) == bool(result.applicable):
		return result  # automatic, or HR's choice is what the rule says anyway
	result.overridden = 1
	value = sum(flt(amount) for _code, amount in rows)
	if manual and not result.applicable:
		result.amount = value
	elif not manual:
		result.amount = 0
	result.applicable = 1 if manual else 0
	result.basis = _("Changed by HR: {0}. Reason: {1}. (Automatic rule: {2})").format(
		_("deducted") if manual else _("not deducted"), (reason or "").strip() or _("not given yet"), result.basis)
	return result


def auto_reissue_deduction(employee, rows, on_date, date_of_joining=None, exclude_issue=None):
	rule = get_reissue_rule()
	on_date = getdate(on_date)
	latest = last_issue(employee, on_date, exclude_issue)
	result = frappe._dict(
		last_issue_date=latest.issue_date if latest else None,
		last_uniform_issue=latest.name if latest else None,
		days_since_last_issue=date_diff(on_date, latest.issue_date) if latest else None,
		applicable=0, amount=0, basis="",
	)
	value = sum(flt(amount) for _code, amount in rows)

	# rule 4: service below the minimum -> its own rule, whatever the days since the last issue
	if rule.service_months and date_of_joining and on_date < getdate(add_months(date_of_joining, rule.service_months)):
		result.applicable = 1
		result.amount = rule.fixed_amount if rule.service_rule == FIXED else value
		result.basis = _("Service below {0} months (joined {1}): deducted, {2}.").format(
			rule.service_months, formatdate(date_of_joining), _(rule.service_rule))
		return result

	# rule 2: reissued within the deduction days of the employee's last uniform issue -> deducted
	if rule.days:
		if latest and result.days_since_last_issue < rule.days:
			result.applicable = 1
			result.amount = value
			result.basis = _("Last uniform issued {0} days ago, within {1} days: deducted, full value of the reissued item(s).").format(
				result.days_since_last_issue, rule.days)
		elif latest:
			result.basis = _("Last uniform issued {0} days ago, not within {1} days: no deduction.").format(
				result.days_since_last_issue, rule.days)
		else:
			result.basis = _("No earlier uniform issue: no deduction.")
	else:
		result.basis = _("Reissue Deduction Days is 0 in Uniform Issue Settings: no deduction.")
	return result


# --- issue from a request ---------------------------------------------------------------------------

@frappe.whitelist()
def make_uniform_issue(source_name, target_doc=None):
	"""Approved request -> Employee Uniform Issue (Source: Reissue Request), for the store to submit.
	An unsubmitted issue already made from the request is opened instead of a second one."""
	from alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue import (
		get_item_details, get_stock_balance,
	)
	from alantech_erp.alantech.doctype.uniform_issue_settings.uniform_issue_settings import get_uniform_defaults

	frappe.has_permission(ISSUE, "create", throw=True)
	request = frappe.get_doc(DOCTYPE, source_name)
	request.check_permission("read")
	if request.status != APPROVED:
		throw(_("Only an Approved request can be issued. {0} is {1}.").format(
			frappe.bold(request.name), _(request.status)))

	draft = frappe.db.get_value(ISSUE, {"uniform_reissue_request": request.name, "docstatus": 0}, "name")
	if draft:
		return frappe.get_doc(ISSUE, draft)

	warehouse = get_uniform_defaults(company=request.company).default_source_warehouse
	# rule 3: no issue without stock (Employee Uniform Issue checks it again on save)
	if warehouse:
		available = flt(get_stock_balance(request.uniform_item, warehouse, nowdate()))
		if available < flt(request.qty):
			throw(_("Stock not available: {0} in warehouse {1} has {2}, {3} needed.").format(
				frappe.bold(request.item_label()), frappe.bold(warehouse), available, flt(request.qty)),
				title=_("Stock not available"))

	details = get_item_details(request.uniform_item, warehouse, _check_permission=False)
	doc = frappe.new_doc(ISSUE)
	doc.update({
		"issue_date": nowdate(),
		"company": request.company,
		"employee": request.employee,
		"employee_name": request.employee_name,
		"department": request.department,
		"designation": request.designation,
		"source": FROM_REQUEST,
		"uniform_reissue_request": request.name,
		"reissue_reason": request.reason,
		"reason_detail": request.reason_detail,
		# HR's own choice on the request travels with it
		"deduction_set_manually": request.deduction_set_manually,
		"deduction_change_reason": request.deduction_change_reason,
		"salary_deduction_applicable": request.salary_deduction_applicable if request.deduction_set_manually else 0,
		"source_warehouse": warehouse,
	})
	doc.append("items", {
		"item_code": request.uniform_item, "item_name": details.item_name, "size": request.size,
		"qty": request.qty, "uom": details.uom, "rate": details.rate, "amount": flt(request.qty) * flt(details.rate),
	})
	doc.total_qty = flt(request.qty)
	doc.total_amount = flt(request.qty) * flt(details.rate)
	return doc


def on_issue_submit(issue):
	"""Employee Uniform Issue on_submit: its request is Issued."""
	if issue.source == FROM_REQUEST and issue.uniform_reissue_request:
		frappe.db.set_value(DOCTYPE, issue.uniform_reissue_request,
		                    {"status": ISSUED, "employee_uniform_issue": issue.name, "issue_date": issue.issue_date})


def on_issue_cancel(issue):
	"""Employee Uniform Issue on_cancel: its request is back to Approved, to be issued again."""
	if issue.uniform_reissue_request and frappe.db.get_value(
			DOCTYPE, issue.uniform_reissue_request, "employee_uniform_issue") == issue.name:
		frappe.db.set_value(DOCTYPE, issue.uniform_reissue_request,
		                    {"status": APPROVED, "employee_uniform_issue": None, "issue_date": None})


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def uniform_item_query(doctype, txt, searchfield, start, page_len, filters):
	"""Uniform Item on the request: enabled stock items of the Uniform Item Group. Employees may not
	read Item, so the search runs without their permissions (item code and name only)."""
	conditions = {"disabled": 0, "is_stock_item": 1, "has_variants": 0}
	groups, _group = uniform_item_groups()
	if groups:
		conditions["item_group"] = ["in", list(groups)]
	return frappe.get_all(
		"Item", filters=conditions,
		or_filters={"name": ["like", f"%{txt}%"], "item_name": ["like", f"%{txt}%"]},
		fields=["name", "item_name"], order_by="item_name asc",
		start=cint(start), page_length=cint(page_len), as_list=True,
	)


# --- notifications ----------------------------------------------------------------------------------

def get_hr_users():
	users = frappe.get_all("Has Role", filters={"role": ["in", ["HR Manager", "HR User"]], "parenttype": "User"},
	                       pluck="parent", distinct=True)
	if not users:
		return []
	return frappe.get_all("User", filters={"name": ["in", users], "enabled": 1, "user_type": "System User"}, pluck="name")


def notify(users, subject, doc, message):
	from alantech_erp.alantech.doctype.document.document import send_notification

	send_notification([u for u in users if u != frappe.session.user], subject, message, doc)


# --- permissions (hooks.py) -------------------------------------------------------------------------

def is_hr(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(HR_ROLES & set(frappe.get_roles(user)))


def can_issue(user=None):
	return bool(frappe.has_permission(ISSUE, "create", user=user or frappe.session.user))


def own_employees(user):
	return frappe.get_all("Employee", filters={"user_id": user}, pluck="name") if user != "Guest" else []


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if is_hr(user):
		return ""
	own = own_employees(user)
	conditions = []
	if own:
		conditions.append("`tab{0}`.`employee` in ({1})".format(DOCTYPE, ", ".join(frappe.db.escape(e) for e in own)))
	if can_issue(user):
		conditions.append("`tab{0}`.`status` in ({1})".format(DOCTYPE, ", ".join(frappe.db.escape(s) for s in STORE_STATUSES)))
	return "({0})".format(" or ".join(conditions)) if conditions else "1=0"


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_hr(user):
		return True
	if ptype in ("read", "select", "print", "email", "report", "export") and doc.get("status") in STORE_STATUSES \
			and can_issue(user):
		return True
	if not doc.get("employee"):
		return ptype in ("create", "read", "select", "write")  # a new request before the employee is picked
	return doc.employee in own_employees(user)


@frappe.whitelist(methods=["POST"])
def request_uniform(uniform_item, qty=1, reason=None, reason_detail=None, size=None, photo=None):
	"""Employee profile, Uniform section, "Request Uniform": the signed-in employee's own request, sent
	to HR for approval in one step (Draft -> Pending). The employee is taken from the session, never from
	the caller. The DocType's permissions and validations apply, as on the form."""
	employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"}, "name")
	if not employee:
		throw(_("Your user is not linked to an Active employee. Contact HR."))
	doc = frappe.new_doc(DOCTYPE)
	doc.update({
		"employee": employee, "uniform_item": uniform_item, "size": size, "qty": flt(qty),
		"reason": reason, "reason_detail": reason_detail, "photo": photo,
	})
	doc.insert()
	doc.send_for_approval()
	return doc.name


@frappe.whitelist()
def get_employee_requests(employee):
	"""Employee profile, Uniform section: the reissue requests of this employee, newest first.

	frappe.get_list applies the permission query, so an employee sees only their own requests (HR all)."""
	frappe.has_permission("Employee", "read", doc=employee, throw=True)
	return frappe.get_list(
		DOCTYPE,
		filters={"employee": employee},
		fields=["name", "request_date", "status", "uniform_item", "item_name", "size", "qty", "reason",
		        "issue_date", "employee_uniform_issue"],
		order_by="request_date desc, creation desc",
		limit_page_length=0,
	)
