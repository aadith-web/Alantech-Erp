# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Disciplinary Case: one incident for one employee, moved through a fixed status flow.

ClickUp: https://app.clickup.com/t/14yr2e58rwt (form + status flow),
https://app.clickup.com/t/14yr2e58rwu (committee decision + approval rule);
parent 14yr2e58rwr, Disciplinary process.

Fields: employee, incident date, description, evidence attachments (child table Disciplinary
Case Evidence, one Attach row per file), investigator (User), status; Committee Decision
(decision, reason, decided on); Approval (approval authority, approved by / on, authority remarks).

Workflow "Disciplinary Case" (created by execute(), create-only), status field = `status`:

    Open -> Under Investigation -> [Suspended] -> Committee Hearing -> Decision Pending Approval
         -> Pending HR Approval -> Approved -> Action Applied -> Closed -> Appealed
         -> Committee Hearing / Closed
    Decision Pending Approval / Pending HR Approval -Reject-> Committee Hearing (back to the committee)

  Open -> Under Investigation            HR User / HR Manager, only once an investigator is set
  Under Investigation -> Suspended       HR Manager
  Under Investigation / Suspended
    -> Committee Hearing                 the assigned investigator (any employee: transition role
                                         Employee + condition investigator == user), or HR Manager
  Committee Hearing
    -> Decision Pending Approval         HR Manager; needs decision, reason and decided on
  Decision Pending Approval              step 1, the employee's Reports To ("Approve Decision" ->
    -> Pending HR Approval / Reject      Pending HR Approval, "Reject" -> Committee Hearing): only
                                         the case's Reports To approver (transition role Employee +
                                         condition approval_authority == user)
                                         No Reports To approver (no Reports To, the manager has no
                                         login, or the manager is the HR Manager, i.e. the employee
                                         with the HR Manager designation): HR Manager decides
                                         in one step, "Approve Decision" -> Approved (same rule as
                                         the Leave Approval workflow, setup/leave_workflow.py)
  Pending HR Approval                    step 2, HR Manager: "Approve Decision" -> Approved,
    -> Approved / Reject                 "Reject" -> Committee Hearing; never the step 1 approver
                                         (e.g. the Managing Director holds the HR Manager role)
  every later step                       HR Manager
Anyone else does not get the approve / reject actions; setting the status by hand raises a
PermissionError.

Investigator: filled automatically from the employee's Reports To (that employee's login); with
no Reports To (or a manager without an enabled login) the HR Manager (setup/approvers.
hr_manager_user). Filled when the case is created (form: as soon as the employee is picked, via
get_default_investigator); HR may pick someone else before the investigation starts.

Committee decision: editable only while the case is in Committee Hearing. Reports To approver
(field approval_authority): set by the server from the employee's Reports To on every save up to
Committee Hearing, so it follows Reports To changes until the decision is submitted; then fixed.
While step 1 is pending an HR Manager may hand it to someone else (manager away / left), never to
themselves. The authority was confirmed on 2026-12-02 (ClickUp 14yr2e58rwz):
Reports To first, then HR Manager. The case records step 1's date (manager approved on) and the
final approver and date (approved by / on); on Reject the remarks go to the case timeline and the
next submission starts with blank remarks.

Frappe checks on every save (form, API, import) that a status change is an allowed transition
for the user's roles and the transition's condition.

Who sees / edits a case (has_permission + get_permission_query_conditions):
- HR User / HR Manager: all cases, read and write.
- The assigned investigator: their cases; may edit the incident (date, description, evidence)
  while the case is Open / Under Investigation / Suspended, read only after that. Any employee
  with a login can be picked (employee_user_query); the Employee role's read/write DocPerm is
  narrowed to this by has_permission.
- The Reports To approver: their cases, read only, except Authority Remarks while step 1 is
  pending.
- The employee the case is about: nothing until the case is Closed (or Appealed after closing),
  then read only. This also applies to an employee who holds an HR role.
- Everyone else: nothing. Administrator / System Manager: everything.
The Employee / Company / Department / Designation links ignore User Permissions: every employee's
login is restricted to their own Employee record, which would otherwise hide each case from its
investigator and approvers. The rules above decide who sees a case.

Letters (ClickUp 14yr2e58rwv): Generate Letter on an Approved case (HR only) fills a Disciplinary
Letter Template (English or Arabic) with the case's fields, makes a Disciplinary Letter Log with
the text, and attaches the PDF printed with the "Disciplinary Letter" print format. The case's
Connections show its letters. execute() also creates a Warning and a Suspension template
(create-only).

Payroll (ClickUp 14yr2e58rww): the committee records the salary action with the decision
(locked with it after the hearing). Salary Hold: from date + number of payroll periods. Salary
Reduction: amount, deduction component (default "Disciplinary Deduction", created by execute())
and payroll date. Submit for Approval checks they are filled, that the employee has a Salary
Structure Assignment then, and that the period is not paid yet (no submitted Salary Slip). Only
"Apply Action" (Approved -> Action Applied) creates and submits the HRMS record, linked on the
case: Salary Withholding (Payroll Entry still makes the slip, as Withheld: it is left out of the
bank entry until HR releases it) or Additional Salary (deduction on the slip of that payroll
date, ref = this case). Nothing reaches payroll before approval.

Suspension and cleared employee (ClickUp 14yr2e58rwx):
- Suspend (HR Manager) needs Suspended From + Suspension Hold (payroll periods, the expected
  length). It sets the Employee's status to Suspended and holds the salary from that date with a
  Salary Withholding (suspension_withholding). No Salary Structure Assignment: nothing to hold,
  noted on the case.
- Decision "Cleared" (with Employee Resumes On) is approved like any decision; then "Clear and
  Close" (Approved -> Closed, instead of Apply Action) ends the suspension hold: withheld periods
  whose payroll has not run yet are taken out of the withholding (they pay normally), periods
  already withheld stay on it and their net pay is shown as Held Salary to Release. HR pays it
  with HRMS's Payroll Entry > Make Bank Entry for withheld salaries (HRMS marks the cycles
  released). An HRMS Arrear is not used: it only pays salary structure differences, and the
  withheld slips are already calculated in full. The employee is set back to Active.

Grievances and escalation (ClickUp 14yr2e58rwy): grievance.py (Employee Grievance linked to the
case, its conversation copied to the case timeline) and escalation.py (due date per status /
level, daily escalation Reports To -> HR Manager -> Managing Director; the person escalated to
may read the case).

Hooks (hooks.py): permission_query_conditions, has_permission, after_migrate -> execute.
The first version used a Disciplinary Investigator role; patches/v16/disciplinary_case_investigator.py
moves an existing workflow to the Employee role.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, now_datetime, today

DOCTYPE = "Disciplinary Case"
WORKFLOW = "Disciplinary Case"
INVESTIGATOR_ROLE = "Employee"  # every employee may be picked
HR_ROLES = {"HR Manager", "HR User"}
ADMIN_ROLES = {"System Manager"}

OPEN = "Open"
INVESTIGATION_STATES = ("Open", "Under Investigation", "Suspended")
EMPLOYEE_VISIBLE_STATES = ("Closed", "Appealed")

COMMITTEE_HEARING = "Committee Hearing"
PENDING_APPROVAL = "Decision Pending Approval"  # step 1: Reports To
PENDING_HR = "Pending HR Approval"  # step 2: HR Manager
PENDING_STATES = (PENDING_APPROVAL, PENDING_HR)
APPROVED = "Approved"
HR_MANAGER = "HR Manager"
# up to the hearing the Reports To approver follows the employee's Reports To
AUTHORITY_AUTO_STATES = (*INVESTIGATION_STATES, COMMITTEE_HEARING)

DECISIONS = ("No Action", "Warning", "Salary Reduction", "Salary Hold", "Dismissal", "Cleared")
CLEARED = "Cleared"
SUSPENDED = "Suspended"
CLOSED = "Closed"
SUSPENSION_FIELDS = ("suspended_from", "suspension_hold_cycles")
DECISION_FIELDS = ("decision", "decision_reason", "decided_on")
# payroll (14yr2e58rww)
SALARY_HOLD, SALARY_REDUCTION = "Salary Hold", "Salary Reduction"
ACTION_APPLIED = "Action Applied"
DEDUCTION_COMPONENT = ("Disciplinary Deduction", "DISD")
SALARY_FIELDS = {
	SALARY_HOLD: ("salary_action_from", "hold_cycles"),
	SALARY_REDUCTION: ("salary_action_from", "reduction_amount", "deduction_component"),
	CLEARED: ("resumed_on",),
}
ALL_SALARY_FIELDS = ("salary_action_from", "hold_cycles", "reduction_amount", "deduction_component", "resumed_on")
# recorded by the committee: changed only during the hearing
COMMITTEE_FIELDS = (*DECISION_FIELDS, *ALL_SALARY_FIELDS)

IS_INVESTIGATOR = "doc.investigator == frappe.session.user"
IS_AUTHORITY = "doc.approval_authority == frappe.session.user"
HR_ONLY = "not doc.approval_authority"  # no Reports To approver: HR Manager decides in one step
NOT_STEP_ONE = "doc.approval_authority != frappe.session.user"  # step 2 is someone else
AUTHORITY_ROLE = "Employee"  # every manager is an employee

# what a user without an HR role may change: the investigator the incident, the authority remarks
INVESTIGATOR_FIELDS = {"incident_date", "description", "evidence"}
AUTHORITY_FIELDS = {"approval_remarks"}

# state, roles that may edit the form in that state, style
STATES = [
	("Open", ("HR Manager", "HR User"), "Primary"),
	("Under Investigation", ("HR Manager", "HR User", INVESTIGATOR_ROLE), "Info"),
	("Suspended", ("HR Manager", "HR User", INVESTIGATOR_ROLE), "Warning"),
	("Committee Hearing", ("HR Manager", "HR User"), "Info"),
	("Decision Pending Approval", ("HR Manager", AUTHORITY_ROLE), "Warning"),
	("Pending HR Approval", ("HR Manager",), "Warning"),
	("Approved", ("HR Manager",), "Success"),
	("Action Applied", ("HR Manager",), "Success"),
	("Closed", ("HR Manager",), "Inverse"),
	("Appealed", ("HR Manager",), "Danger"),
]

TRANSITIONS = [
	# state, action, next state, role, condition
	("Open", "Start Investigation", "Under Investigation", "HR Manager", "doc.investigator"),
	("Open", "Start Investigation", "Under Investigation", "HR User", "doc.investigator"),
	("Under Investigation", "Suspend", "Suspended", "HR Manager", None),
	("Under Investigation", "Refer to Committee", "Committee Hearing", INVESTIGATOR_ROLE, IS_INVESTIGATOR),
	("Under Investigation", "Refer to Committee", "Committee Hearing", "HR Manager", None),
	("Suspended", "Refer to Committee", "Committee Hearing", INVESTIGATOR_ROLE, IS_INVESTIGATOR),
	("Suspended", "Refer to Committee", "Committee Hearing", "HR Manager", None),
	("Committee Hearing", "Submit for Approval", "Decision Pending Approval", "HR Manager", None),
	("Decision Pending Approval", "Approve Decision", "Pending HR Approval", AUTHORITY_ROLE, IS_AUTHORITY),
	("Decision Pending Approval", "Reject", "Committee Hearing", AUTHORITY_ROLE, IS_AUTHORITY),
	("Decision Pending Approval", "Approve Decision", "Approved", HR_MANAGER, HR_ONLY),
	("Decision Pending Approval", "Reject", "Committee Hearing", HR_MANAGER, HR_ONLY),
	("Pending HR Approval", "Approve Decision", "Approved", HR_MANAGER, NOT_STEP_ONE),
	("Pending HR Approval", "Reject", "Committee Hearing", HR_MANAGER, NOT_STEP_ONE),
	("Approved", "Apply Action", "Action Applied", "HR Manager", "doc.decision != 'Cleared'"),
	("Approved", "Clear and Close", "Closed", "HR Manager", "doc.decision == 'Cleared'"),
	("Action Applied", "Close", "Closed", "HR Manager", None),
	("Closed", "Appeal", "Appealed", "HR Manager", None),
	("Appealed", "Reopen Hearing", "Committee Hearing", "HR Manager", None),
	("Appealed", "Close", "Closed", "HR Manager", None),
]


class DisciplinaryCaseError(frappe.ValidationError):
	pass


class DisciplinaryCase(Document):
	def validate(self):
		self.validate_incident_date()
		self.validate_investigator()
		self.set_investigator_details()
		self.validate_approval_authority()
		self.validate_locked_fields()
		self.validate_decision()
		self.clear_unused_salary_fields()
		self.on_status_change()
		from alantech_erp.alantech.doctype.disciplinary_case.escalation import set_due_date

		set_due_date(self)

	def validate_incident_date(self):
		if self.incident_date and getdate(self.incident_date) > getdate(today()):
			frappe.throw(
				_("Incident Date cannot be in the future."), DisciplinaryCaseError, title=_("Invalid Incident Date")
			)

	def validate_investigator(self):
		if not self.investigator and self.is_new():
			self.investigator = default_investigator(self.employee)
		if not self.investigator:
			if self.status and self.status != OPEN:
				frappe.throw(
					_("Assign an investigator before the investigation starts."),
					DisciplinaryCaseError,
					title=_("Investigator Required"),
				)
			return
		if self.investigator == frappe.db.get_value("Employee", self.employee, "user_id"):
			frappe.throw(
				_("The employee cannot investigate their own case."),
				DisciplinaryCaseError,
				title=_("Invalid Investigator"),
			)
		if not frappe.db.exists("Employee", {"user_id": self.investigator, "status": "Active"}):
			frappe.throw(
				_("{0} is not the user of an active employee. Pick the investigator from the employee list.").format(
					frappe.bold(self.investigator)
				),
				DisciplinaryCaseError,
				title=_("Invalid Investigator"),
			)

	def set_investigator_details(self):
		"""Investigator Name shows "Employee Name (Employee ID)"; the User link alone shows the login."""
		details = employee_of_user(self.investigator) if self.investigator else {}
		self.investigator_employee = details.get("employee")
		self.investigator_name = details.get("label")

	def validate_approval_authority(self):
		before = self.get_doc_before_save()
		if (before.status if before else OPEN) in AUTHORITY_AUTO_STATES:
			self.approval_authority = reports_to_approver(self.employee)
		details = employee_of_user(self.approval_authority) if self.approval_authority else {}
		self.approval_authority_employee = details.get("employee")
		self.approval_authority_name = details.get("label")
		if not self.approval_authority:
			return
		if not details or AUTHORITY_ROLE not in frappe.get_roles(self.approval_authority):
			frappe.throw(
				_("{0} is not the user of an active employee. Pick the approver from the employee list.").format(
					frappe.bold(self.approval_authority)
				),
				DisciplinaryCaseError,
				title=_("Invalid Approver"),
			)
		if self.approval_authority == frappe.db.get_value("Employee", self.employee, "user_id"):
			frappe.throw(
				_("The employee cannot approve the decision on their own case."),
				DisciplinaryCaseError,
				title=_("Invalid Approver"),
			)

	def validate_locked_fields(self):
		"""Who may change what, judged by the status the case had before this save."""
		before = self.get_doc_before_save()
		status = before.status if before else OPEN
		changed = self.changed_fields(before)
		if status in AUTHORITY_AUTO_STATES:
			changed.discard("approval_authority")  # set by the server from Reports To

		if changed & set(COMMITTEE_FIELDS) and status != COMMITTEE_HEARING:
			frappe.throw(
				_("The committee decision can only be recorded or changed while the case is in Committee Hearing."),
				DisciplinaryCaseError,
				title=_("Decision Locked"),
			)
		if "approval_authority" in changed:
			# step 1 pending: an HR Manager may hand it to someone else (manager away / left), never to themselves
			reassign = status == PENDING_APPROVAL and HR_MANAGER in frappe.get_roles()
			if not reassign:
				frappe.throw(
					_("The Reports To approver can only be changed by an HR Manager while the decision waits for it."),
					DisciplinaryCaseError,
					title=_("Approval Authority Locked"),
				)
			if self.approval_authority == frappe.session.user:
				frappe.throw(
					_("You cannot make yourself the approver of a decision pending approval."),
					frappe.PermissionError,
					title=_("Not Allowed"),
				)
		if changed & set(SUSPENSION_FIELDS) and status not in (OPEN, "Under Investigation"):
			frappe.throw(
				_("Suspended From and Suspension Hold can only be changed before the employee is suspended."),
				DisciplinaryCaseError,
				title=_("Suspension Locked"),
			)
		if "approval_remarks" in changed and status not in PENDING_STATES:
			frappe.throw(
				_("Authority Remarks can only be written while the decision is pending approval."),
				DisciplinaryCaseError,
				title=_("Remarks Locked"),
			)

		user = frappe.session.user
		if not before or is_hr(user):
			return
		allowed = set()
		if self.investigator == user and status in INVESTIGATION_STATES:
			allowed |= INVESTIGATOR_FIELDS
		if self.approval_authority == user and status == PENDING_APPROVAL:
			allowed |= AUTHORITY_FIELDS
		refused = changed - allowed
		if refused:
			labels = ", ".join(_(self.meta.get_label(f)) for f in sorted(refused))
			frappe.throw(
				_("You cannot change {0} on this disciplinary case. Only HR can.").format(labels),
				frappe.PermissionError,
				title=_("Not Allowed"),
			)

	def changed_fields(self, before):
		"""Fields a user typed in that differ from the saved case (all filled ones on a new case).
		Read-only fields are set by the server (fetches, names, approval stamp) and not counted."""
		changed = set()
		for df in self.meta.fields:
			if df.read_only or df.fieldtype in frappe.model.no_value_fields or df.fieldname == "status":
				continue
			if df.fieldtype == "Table":
				rows = lambda doc: [(r.file, r.evidence_description) for r in doc.get(df.fieldname)]  # noqa: E731
				if not before and self.get(df.fieldname) or before and rows(self) != rows(before):
					changed.add(df.fieldname)
			elif not before:
				if self.get(df.fieldname):
					changed.add(df.fieldname)
			elif str(self.get(df.fieldname) or "") != str(before.get(df.fieldname) or ""):
				changed.add(df.fieldname)
		return changed

	def validate_decision(self):
		if self.decision and self.decision not in DECISIONS:
			frappe.throw(_("Pick a decision from the list."), DisciplinaryCaseError, title=_("Invalid Decision"))
		if self.decided_on:
			if getdate(self.decided_on) > getdate(today()):
				frappe.throw(
					_("Decided On cannot be in the future."), DisciplinaryCaseError, title=_("Invalid Decision Date")
				)
			if self.incident_date and getdate(self.decided_on) < getdate(self.incident_date):
				frappe.throw(
					_("Decided On cannot be before the Incident Date."),
					DisciplinaryCaseError,
					title=_("Invalid Decision Date"),
				)

	def clear_unused_salary_fields(self):
		"""Only the fields of the chosen decision are kept (a changed decision drops the others)."""
		keep = SALARY_FIELDS.get(self.decision, ())
		for field in ALL_SALARY_FIELDS:
			if field not in keep and self.get(field):
				self.set(field, None)

	def validate_salary_action(self):
		"""Submit for Approval / Apply Action: everything payroll needs is there and can still apply."""
		fields = SALARY_FIELDS.get(self.decision)
		if not fields:
			return
		missing = [_(self.meta.get_label(f)) for f in fields if not self.get(f)]
		if missing:
			frappe.throw(
				_("A {0} needs {1}.").format(_(self.decision), ", ".join(missing)),
				DisciplinaryCaseError,
				title=_("Salary Action Incomplete"),
			)
		if self.decision == CLEARED:
			if self.suspended_from and getdate(self.resumed_on) < getdate(self.suspended_from):
				frappe.throw(
					_("Employee Resumes On cannot be before Suspended From."), DisciplinaryCaseError,
					title=_("Invalid Resume Date"),
				)
			return
		if self.decision == SALARY_HOLD and self.suspension_withholding:
			suspension_end = frappe.db.get_value(
				"Salary Withholding", {"name": self.suspension_withholding, "docstatus": 1}, "to_date"
			)
			if suspension_end and getdate(self.salary_action_from) <= getdate(suspension_end):
				frappe.throw(
					_("The salary is already held for the suspension until {0}. Start this hold after that date.").format(
						frappe.format(suspension_end, {"fieldtype": "Date"})
					),
					DisciplinaryCaseError,
					title=_("Overlapping Salary Hold"),
				)
		if self.decision == SALARY_HOLD and cint(self.hold_cycles) < 1:
			frappe.throw(_("Hold the salary for at least one payroll period."), DisciplinaryCaseError)
		if self.decision == SALARY_REDUCTION:
			if flt(self.reduction_amount) <= 0:
				frappe.throw(_("The reduction amount must be more than zero."), DisciplinaryCaseError)
			if frappe.db.get_value("Salary Component", self.deduction_component, "type") != "Deduction":
				frappe.throw(
					_("{0} is not a deduction component.").format(frappe.bold(self.deduction_component)),
					DisciplinaryCaseError,
				)
		start = self.salary_action_from
		if not frappe.db.exists(
			"Salary Structure Assignment", {"employee": self.employee, "docstatus": 1, "from_date": ["<=", start]}
		):
			frappe.throw(
				_("{0} has no Salary Structure Assignment on {1}, so payroll cannot apply this decision.").format(
					frappe.bold(self.employee_name or self.employee), frappe.format(start, {"fieldtype": "Date"})
				),
				DisciplinaryCaseError,
				title=_("No Salary Structure"),
			)
		paid = paid_slip(self.employee, start)
		if paid:
			frappe.throw(
				_("Payroll for {0} is already done (Salary Slip {1}). Pick a date in a later payroll period.").format(
					frappe.format(start, {"fieldtype": "Date"}), paid
				),
				DisciplinaryCaseError,
				title=_("Payroll Already Processed"),
			)

	def on_update(self):
		from alantech_erp.alantech.doctype.disciplinary_case.notifications import notify_changes

		notify_changes(self)  # bell + email to whoever acts next (notifications.py)
		if not self.has_value_changed("status"):
			return
		if self.status == ACTION_APPLIED:
			self.send_to_payroll()
		elif self.status == SUSPENDED:
			self.suspend_employee()
		elif self.status == CLOSED and self.decision == CLEARED and not self.cleared_on:
			self.clear_employee()

	# ------------------------------------------------------------------ suspension (14yr2e58rwx)
	def validate_suspension(self):
		missing = [_(self.meta.get_label(f)) for f in SUSPENSION_FIELDS if not self.get(f)]
		if missing:
			frappe.throw(
				_("Fill in {0} before suspending the employee.").format(", ".join(missing)),
				DisciplinaryCaseError,
				title=_("Suspension Incomplete"),
			)
		if cint(self.suspension_hold_cycles) < 1:
			frappe.throw(_("Hold the salary for at least one payroll period."), DisciplinaryCaseError)
		if self.incident_date and getdate(self.suspended_from) < getdate(self.incident_date):
			frappe.throw(
				_("Suspended From cannot be before the Incident Date."), DisciplinaryCaseError,
				title=_("Invalid Suspension Date"),
			)

	def suspend_employee(self):
		"""Suspend: Employee status Suspended and the salary held from Suspended From."""
		frappe.db.set_value("Employee", self.employee, "status", "Suspended")
		if self.suspension_withholding:
			return
		start = self.suspended_from
		if not frappe.db.exists(
			"Salary Structure Assignment", {"employee": self.employee, "docstatus": 1, "from_date": ["<=", start]}
		):
			self.add_comment(
				"Info", _("Employee suspended. No Salary Structure Assignment on {0}: no salary to hold.").format(
					frappe.format(start, {"fieldtype": "Date"})
				),
			)
			return
		paid = paid_slip(self.employee, start)
		if paid:
			frappe.throw(
				_("Payroll for {0} is already done (Salary Slip {1}). Pick a Suspended From in a later payroll period.").format(
					frappe.format(start, {"fieldtype": "Date"}), paid
				),
				DisciplinaryCaseError,
				title=_("Payroll Already Processed"),
			)
		record = frappe.get_doc(
			{
				"doctype": "Salary Withholding",
				"employee": self.employee,
				"posting_date": today(),
				"from_date": start,
				"number_of_withholding_cycles": cint(self.suspension_hold_cycles),
				"reason_for_withholding_salary": _("Suspended: Disciplinary Case {0}").format(self.name),
			}
		)
		record.flags.ignore_permissions = True  # the workflow already allowed Suspend
		record.insert()
		record.submit()
		self.db_set("suspension_withholding", record.name)
		self.add_comment("Info", _("Employee suspended; salary held: Salary Withholding {0}").format(record.name))

	def clear_employee(self):
		"""Clear and Close: back to work, the suspension hold ended, the held salary ready to release."""
		held = 0
		if self.suspension_withholding:
			held = end_withholding(self.suspension_withholding)
		if frappe.db.get_value("Employee", self.employee, "status") == "Suspended":
			frappe.db.set_value("Employee", self.employee, "status", "Active")
		self.db_set({"cleared_on": today(), "held_salary_to_release": held})
		note = _("Employee cleared; back at work on {0}.").format(frappe.format(self.resumed_on, {"fieldtype": "Date"}))
		if held:
			note += " " + _(
				"Held salary {0} is ready to release: Payroll Entry > Make Bank Entry for withheld salaries."
			).format(frappe.format(held, {"fieldtype": "Currency"}))
		self.add_comment("Info", note)

	def send_to_payroll(self):
		"""Apply Action: the approved hold / reduction becomes an HRMS payroll record (only once)."""
		if self.decision == SALARY_HOLD and not self.salary_withholding:
			self.validate_salary_action()
			record = frappe.get_doc(
				{
					"doctype": "Salary Withholding",
					"employee": self.employee,
					"posting_date": today(),
					"from_date": self.salary_action_from,
					"number_of_withholding_cycles": cint(self.hold_cycles),
					"reason_for_withholding_salary": _("Disciplinary Case {0}: {1}").format(
						self.name, self.decision_reason or ""
					),
				}
			)
			field = "salary_withholding"
		elif self.decision == SALARY_REDUCTION and not self.additional_salary:
			self.validate_salary_action()
			record = frappe.get_doc(
				{
					"doctype": "Additional Salary",
					"employee": self.employee,
					"company": self.company,
					"currency": frappe.get_cached_value("Company", self.company, "default_currency"),
					"salary_component": self.deduction_component,
					"amount": flt(self.reduction_amount),
					"payroll_date": self.salary_action_from,
					"overwrite_salary_structure_amount": 0,
					"ref_doctype": DOCTYPE,
					"ref_docname": self.name,
				}
			)
			field = "additional_salary"
		else:
			return
		record.flags.ignore_permissions = True  # the workflow already allowed Apply Action
		record.insert()
		record.submit()
		self.db_set(field, record.name)
		self.add_comment(
			"Info", _("{0} sent to payroll: {1} {2}").format(_(self.decision), _(record.doctype), record.name)
		)

	def on_status_change(self):
		before = self.get_doc_before_save()
		old, new = (before.status if before else OPEN), self.status
		if old == new:
			return
		user = frappe.session.user
		if new == PENDING_APPROVAL:
			missing = [_(self.meta.get_label(f)) for f in DECISION_FIELDS if not self.get(f)]
			if missing:
				frappe.throw(
					_("Fill in {0} before submitting the decision for approval.").format(", ".join(missing)),
					DisciplinaryCaseError,
					title=_("Decision Incomplete"),
				)
			self.validate_salary_action()
			self.approval_remarks = None  # a fresh approval round
		if new == SUSPENDED:
			self.validate_suspension()

		# the workflow offers approve / reject only to the right person; this also stops a status set by hand
		if old == PENDING_APPROVAL:
			if self.approval_authority and user != self.approval_authority:
				frappe.throw(
					_("Only the Reports To approver ({0}) can approve or reject this decision now.").format(
						self.approval_authority_name or self.approval_authority
					),
					frappe.PermissionError,
					title=_("Not Allowed"),
				)
			if not self.approval_authority and HR_MANAGER not in frappe.get_roles(user):
				frappe.throw(
					_("Only an HR Manager can approve or reject this decision."),
					frappe.PermissionError,
					title=_("Not Allowed"),
				)
		if old == PENDING_HR and (HR_MANAGER not in frappe.get_roles(user) or user == self.approval_authority):
			frappe.throw(
				_("Only an HR Manager other than the Reports To approver can approve or reject this decision now."),
				frappe.PermissionError,
				title=_("Not Allowed"),
			)

		if new == PENDING_HR:
			self.manager_approved_on = now_datetime()
		elif new == APPROVED:
			self.approved_by = user
			self.approved_on = now_datetime()
		elif old in PENDING_STATES and new == COMMITTEE_HEARING:
			self.add_comment(
				"Comment",
				_("Decision {0} rejected by {1}. {2}").format(
					frappe.bold(_(self.decision)),
					frappe.utils.get_fullname(user),
					self.approval_remarks or "",
				).strip(),
			)
		if new == COMMITTEE_HEARING:
			self.approved_by = self.approved_on = self.manager_approved_on = None


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def employee_user_query(doctype, txt, searchfield, start, page_len, filters):
	"""Investigator / Approval Authority fields: the users of all active employees, shown with the
	employee's name and ID. The employee the case is about (filters.employee) and filters.exclude_user
	are left out. Employees without a login are not listed (they could not open the case)."""
	emp = frappe.qb.DocType("Employee")
	user = frappe.qb.DocType("User")
	like = f"%{txt}%"
	query = (
		frappe.qb.from_(emp)
		.join(user)
		.on(user.name == emp.user_id)
		.select(emp.user_id, emp.employee_name, emp.name)
		.where(
			(emp.status == "Active")
			& (user.enabled == 1)
			& (emp.user_id.like(like) | emp.employee_name.like(like) | emp.name.like(like))
		)
		.orderby(emp.employee_name)
		.limit(page_len)
		.offset(start)
	)
	filters = filters or {}
	if filters.get("employee"):
		query = query.where(emp.name != filters["employee"])
	if filters.get("exclude_user"):
		query = query.where(emp.user_id != filters["exclude_user"])
	return query.run()


investigator_query = employee_user_query  # first name of the query (14yr2e58rwt)


@frappe.whitelist()
def get_investigator_details(user: str):
	"""The user's active employee: {"employee": ID, "label": "Name (ID)"}; {} if none.
	Used by the form for the Investigator and the Approval Authority."""
	if not frappe.has_permission(DOCTYPE, "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return employee_of_user(user)


def employee_of_user(user):
	row = frappe.db.get_value(
		"Employee", {"user_id": user, "status": "Active"}, ["name", "employee_name"], as_dict=True
	)
	if not row:
		return {}
	return {"employee": row.name, "label": f"{row.employee_name} ({row.name})"}


def manager_user_of(employee):
	"""The enabled login of the employee's Reports To, or None."""
	reports_to = frappe.db.get_value("Employee", employee, "reports_to") if employee else None
	user = frappe.db.get_value("Employee", reports_to, "user_id") if reports_to else None
	return user if user and frappe.db.get_value("User", user, "enabled") else None


def default_investigator(employee):
	"""Reports To's login; with none, the HR Manager. Never the employee themselves."""
	from alantech_erp.setup.approvers import hr_manager_user

	if not employee:
		return None
	user = manager_user_of(employee) or hr_manager_user()
	return None if user == frappe.db.get_value("Employee", employee, "user_id") else user


@frappe.whitelist()
def get_default_investigator(employee: str):
	"""Form: the investigator for a newly picked employee, with its "Name (ID)" label."""
	if not frappe.has_permission(DOCTYPE, "create"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	user = default_investigator(employee)
	return {"user": user, **employee_of_user(user)} if user else {}


def reports_to_approver(employee):
	"""Step 1 approver: the user of the employee's Reports To. None (HR Manager decides in one
	step) when there is no Reports To, the manager has no enabled login, or the manager is the HR
	Manager (setup/approvers.hr_manager_user, as for leave). A manager who merely holds the HR
	Manager role (e.g. the Managing Director) stays step 1 and cannot also approve step 2."""
	from alantech_erp.setup.approvers import hr_manager_user

	user = manager_user_of(employee)
	if not user or user == hr_manager_user():
		return None
	return user


# ---------------------------------------------------------------------- letters (14yr2e58rwv)
LETTER_LOG = "Disciplinary Letter Log"
LETTER_TEMPLATE = "Disciplinary Letter Template"
LETTER_PRINT_FORMAT = "Disciplinary Letter"
LANGUAGES = {"English": "body_en", "Arabic": "body_ar"}
DECISIONS_AR = {
	"No Action": "لا إجراء",
	"Warning": "إنذار",
	"Salary Reduction": "خصم من الراتب",
	"Salary Hold": "إيقاف صرف الراتب",
	"Dismissal": "الفصل من العمل",
	"Cleared": "تبرئة الموظف",
}


class DisciplinaryLetterError(frappe.ValidationError):
	pass


def letter_context(case, language):
	"""What a template can use (listed on the template form)."""
	from frappe.utils import formatdate

	employee = frappe.db.get_value(
		"Employee", case.employee, ["employee_name", "designation", "department", "company", "date_of_joining"],
		as_dict=True,
	) or frappe._dict()
	arabic = language == "Arabic"

	def date(value):
		# right to left text flips 02-12-2026 to 2026-12-02: keep a date left to right (LRI ... PDI)
		text = formatdate(value) if value else ""
		return f"\u2066{text}\u2069" if arabic and text else text

	return {
		"doc": case,
		"employee": employee,
		"company": case.company or employee.company,
		"incident_date": date(case.incident_date),
		"decided_on": date(case.decided_on),
		"decision": DECISIONS_AR.get(case.decision, case.decision) if arabic else _(case.decision or ""),
		"letter_date": date(today()),
		"issued_by": frappe.utils.get_fullname(frappe.session.user),
	}


@frappe.whitelist()
def generate_letter(case: str, template: str, language: str = "English"):
	"""Generate Letter button: only HR, only on an Approved case. Returns the new log's name and PDF."""
	doc = frappe.get_doc(DOCTYPE, case)
	doc.check_permission("read")
	if not is_hr(frappe.session.user):
		frappe.throw(_("Only HR can issue disciplinary letters."), frappe.PermissionError, title=_("Not Allowed"))
	if doc.status != APPROVED:
		frappe.throw(
			_("Letters can only be generated once the decision is approved. This case is {0}.").format(
				frappe.bold(_(doc.status))
			),
			DisciplinaryLetterError,
			title=_("Decision Not Approved"),
		)
	if language not in LANGUAGES:
		frappe.throw(_("Pick English or Arabic."), DisciplinaryLetterError, title=_("Invalid Language"))
	tpl = frappe.get_doc(LETTER_TEMPLATE, template)
	if not tpl.enabled:
		frappe.throw(_("Template {0} is disabled.").format(frappe.bold(template)), DisciplinaryLetterError)
	body = tpl.get(LANGUAGES[language])
	if not body:
		frappe.throw(
			_("Template {0} has no {1} text.").format(frappe.bold(template), _(language)),
			DisciplinaryLetterError,
			title=_("No Letter Text"),
		)

	log = frappe.get_doc(
		{
			"doctype": LETTER_LOG,
			"case": doc.name,
			"employee": doc.employee,
			"employee_name": doc.employee_name,
			"decision": doc.decision,
			"template": tpl.name,
			"letter_type": tpl.letter_type,
			"language": language,
			"date_issued": today(),
			"issued_by": frappe.session.user,
			"issued_by_name": frappe.utils.get_fullname(frappe.session.user),
			"letter_html": frappe.render_template(body, letter_context(doc, language)),
		}
	).insert(ignore_permissions=True)

	pdf = frappe.get_print(LETTER_LOG, log.name, print_format=LETTER_PRINT_FORMAT, doc=log, as_pdf=True)
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{log.name} {tpl.letter_type} Letter {language}.pdf",
			"attached_to_doctype": LETTER_LOG,
			"attached_to_name": log.name,
			"attached_to_field": "file",
			"is_private": 1,
			"content": pdf,
		}
	).insert(ignore_permissions=True)
	log.db_set("file", file.file_url)
	doc.add_comment(
		"Info", _("{0} letter ({1}) issued: {2}").format(_(tpl.letter_type), _(language), log.name)
	)
	return {"name": log.name, "file_url": file.file_url}


DEFAULT_TEMPLATES = {
	"Warning Letter": (
		"Warning",
		"""<p>Date: {{ letter_date }}</p>
<p>To: {{ doc.employee_name }} ({{ doc.employee }})<br>Designation: {{ employee.designation }}<br>Department: {{ employee.department }}</p>
<p><strong>Subject: Warning Letter - Case {{ doc.name }}</strong></p>
<p>Dear {{ doc.employee_name }},</p>
<p>This letter concerns the incident of {{ incident_date }}. After the investigation and the committee hearing, the committee decided on {{ decided_on }}: <strong>{{ decision }}</strong>.</p>
<p>Reason: {{ doc.decision_reason }}</p>
<p>You are hereby formally warned. A repetition of this conduct may lead to further disciplinary action in line with company policy.</p>
<p>Please sign a copy of this letter to acknowledge receipt.</p>
<p>Sincerely,<br>{{ issued_by }}<br>{{ company }}</p>""",
		"""<p>التاريخ: {{ letter_date }}</p>
<p>إلى: {{ doc.employee_name }} ({{ doc.employee }})<br>المسمى الوظيفي: {{ employee.designation }}<br>القسم: {{ employee.department }}</p>
<p><strong>الموضوع: خطاب إنذار - القضية رقم {{ doc.name }}</strong></p>
<p>السيد/السيدة {{ doc.employee_name }}،</p>
<p>يتعلق هذا الخطاب بالواقعة التي حدثت بتاريخ {{ incident_date }}. بعد التحقيق وجلسة اللجنة، قررت اللجنة بتاريخ {{ decided_on }}: <strong>{{ decision }}</strong>.</p>
<p>السبب: {{ doc.decision_reason }}</p>
<p>نوجه إليكم بموجب هذا الخطاب إنذاراً رسمياً، ونحيطكم علماً بأن تكرار هذا السلوك قد يؤدي إلى اتخاذ إجراءات تأديبية أخرى وفقاً لسياسة الشركة.</p>
<p>يُرجى التوقيع على نسخة من هذا الخطاب إقراراً بالاستلام.</p>
<p>وتفضلوا بقبول فائق الاحترام،<br>{{ issued_by }}<br>{{ company }}</p>""",
	),
	"Suspension Letter": (
		"Suspension",
		"""<p>Date: {{ letter_date }}</p>
<p>To: {{ doc.employee_name }} ({{ doc.employee }})<br>Designation: {{ employee.designation }}<br>Department: {{ employee.department }}</p>
<p><strong>Subject: Suspension Letter - Case {{ doc.name }}</strong></p>
<p>Dear {{ doc.employee_name }},</p>
<p>This letter concerns the incident of {{ incident_date }}. After the investigation and the committee hearing, the committee decided on {{ decided_on }}: <strong>{{ decision }}</strong>.</p>
<p>Reason: {{ doc.decision_reason }}</p>
<p>You are suspended from duty with effect from {{ letter_date }} until further notice. During the suspension you may not enter company premises without the permission of the HR department. Your salary for this period is handled as per the approved decision.</p>
<p>Sincerely,<br>{{ issued_by }}<br>{{ company }}</p>""",
		"""<p>التاريخ: {{ letter_date }}</p>
<p>إلى: {{ doc.employee_name }} ({{ doc.employee }})<br>المسمى الوظيفي: {{ employee.designation }}<br>القسم: {{ employee.department }}</p>
<p><strong>الموضوع: خطاب إيقاف عن العمل - القضية رقم {{ doc.name }}</strong></p>
<p>السيد/السيدة {{ doc.employee_name }}،</p>
<p>يتعلق هذا الخطاب بالواقعة التي حدثت بتاريخ {{ incident_date }}. بعد التحقيق وجلسة اللجنة، قررت اللجنة بتاريخ {{ decided_on }}: <strong>{{ decision }}</strong>.</p>
<p>السبب: {{ doc.decision_reason }}</p>
<p>نحيطكم علماً بإيقافكم عن العمل اعتباراً من {{ letter_date }} وحتى إشعار آخر. لا يجوز لكم دخول مقر الشركة خلال فترة الإيقاف إلا بإذن من إدارة الموارد البشرية، وسيتم التعامل مع راتبكم خلال هذه الفترة وفقاً للقرار المعتمد.</p>
<p>وتفضلوا بقبول فائق الاحترام،<br>{{ issued_by }}<br>{{ company }}</p>""",
	),
}


def paid_slip(employee, date):
	"""A submitted Salary Slip covering the date, if payroll for it is done."""
	return frappe.db.get_value(
		"Salary Slip",
		{"employee": employee, "docstatus": 1, "start_date": ["<=", date], "end_date": [">=", date]},
		"name",
	)


def end_withholding(name):
	"""End a Salary Withholding now: periods without a Salary Slip are dropped (they pay normally);
	periods already withheld stay to be released. Returns their net pay still to release."""
	withholding = frappe.get_doc("Salary Withholding", name)
	if withholding.docstatus != 1:
		return 0
	slips = {
		s.salary_withholding_cycle: s
		for s in frappe.get_all(
			"Salary Slip",
			filters={"salary_withholding": name, "docstatus": ["<", 2]},
			fields=["name", "salary_withholding_cycle", "net_pay", "docstatus"],
		)
	}
	kept = [c for c in withholding.cycles if c.name in slips]
	for cycle in withholding.cycles:
		if cycle.name not in slips:
			frappe.db.delete("Salary Withholding Cycle", {"name": cycle.name})
	if not kept:
		withholding.flags.ignore_permissions = True
		withholding.cancel()
		return 0
	frappe.db.set_value(
		"Salary Withholding",
		name,
		{"to_date": max(c.to_date for c in kept), "number_of_withholding_cycles": len(kept)},
	)
	withholding.reload()
	withholding.set_status(update=True)
	return sum(
		flt(slips[c.name].net_pay) for c in kept if not c.is_salary_released and slips[c.name].docstatus == 1
	)


def create_deduction_component():
	"""Create-only: the default component of a Salary Reduction (14yr2e58rww)."""
	name, abbr = DEDUCTION_COMPONENT
	if frappe.db.exists("Salary Component", name):
		return
	frappe.get_doc(
		{
			"doctype": "Salary Component",
			"salary_component": name,
			"salary_component_abbr": abbr,
			"type": "Deduction",
			"depends_on_payment_days": 0,
			"description": "Salary reduction decided on a Disciplinary Case (Additional Salary).",
		}
	).insert(ignore_permissions=True)


def create_default_letter_templates():
	"""Create-only: a template HR edited, renamed or deleted is left alone."""
	if frappe.db.count(LETTER_TEMPLATE):
		return
	for name, (letter_type, body_en, body_ar) in DEFAULT_TEMPLATES.items():
		frappe.get_doc(
			{"doctype": LETTER_TEMPLATE, "template_name": name, "letter_type": letter_type, "enabled": 1,
				"body_en": body_en, "body_ar": body_ar}
		).insert(ignore_permissions=True)


# ---------------------------------------------------------------------- permissions
def is_admin(user):
	return user == "Administrator" or bool(ADMIN_ROLES & set(frappe.get_roles(user)))


def is_hr(user):
	return is_admin(user) or bool(HR_ROLES & set(frappe.get_roles(user)))


def own_employees(user):
	return frappe.get_all("Employee", filters={"user_id": user}, pluck="name") if user != "Guest" else []


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if is_admin(user):
		return ""
	table = f"`tab{DOCTYPE}`"
	visible = ", ".join(frappe.db.escape(s) for s in EMPLOYEE_VISIBLE_STATES)
	employees = own_employees(user)
	own = f"{table}.`employee` in ({', '.join(frappe.db.escape(e) for e in employees)})" if employees else "0"
	own_rule = f"({own} and {table}.`status` in ({visible}))"
	if is_hr(user):
		return f"(not {own} or {table}.`status` in ({visible}))"
	me = frappe.db.escape(user)
	return (
		f"({table}.`investigator` = {me} or {table}.`approval_authority` = {me} "
		f"or {table}.`escalated_to` = {me} or {own_rule})"
	)


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_admin(user):
		return True
	ptype = ptype or "read"
	status = saved_status(doc)
	if doc.get("employee") and doc.employee in own_employees(user):
		# the case is about this user: hidden until closed, then read only
		return ptype in ("read", "print") and status in EMPLOYEE_VISIBLE_STATES
	if is_hr(user):
		return True
	if ptype in ("read", "print"):
		return user in (doc.get("investigator"), doc.get("approval_authority"), doc.get("escalated_to"))
	if ptype == "write":
		return (doc.get("investigator") == user and status in INVESTIGATION_STATES) or (
			doc.get("approval_authority") == user and status == PENDING_APPROVAL
		)
	return False


def saved_status(doc):
	"""The status before this save: a transition out of a state is judged by the state it leaves."""
	if doc.get("name") and not doc.get("__islocal"):
		saved = frappe.db.get_value(DOCTYPE, doc.name, "status")
		if saved:
			return saved
	return doc.get("status") or OPEN


# ---------------------------------------------------------------------- after_migrate
def execute():
	"""The workflow and the starter letter templates. Create-only: what HR changed in the UI is never
	overwritten."""
	create_default_letter_templates()
	create_deduction_component()
	from alantech_erp.alantech.doctype.disciplinary_case import escalation, grievance

	grievance.execute()
	escalation.execute()
	if frappe.db.exists("Workflow", WORKFLOW):
		return
	ensure_states_and_actions()
	frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": WORKFLOW,
			"document_type": DOCTYPE,
			"is_active": 1,
			"workflow_state_field": "status",
			"send_email_alert": 0,
			**workflow_rows(),
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()


def ensure_states_and_actions():
	for state, _roles, style in STATES:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in dict.fromkeys(t[1] for t in TRANSITIONS):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)


def sync_workflow():
	"""Replace the workflow's states and transitions with the ones above (patches use it when the
	flow itself changes)."""
	if not frappe.db.exists("Workflow", WORKFLOW):
		return execute()
	ensure_states_and_actions()
	workflow = frappe.get_doc("Workflow", WORKFLOW)
	rows = workflow_rows()
	workflow.set("states", rows["states"])
	workflow.set("transitions", rows["transitions"])
	workflow.save(ignore_permissions=True)


def workflow_rows():
	return {
		"states": [
			{"state": state, "doc_status": "0", "allow_edit": role}
			for state, roles, _style in STATES
			for role in roles
		],
		"transitions": [
			{"state": s, "action": a, "next_state": n, "allowed": role, "condition": cond, "allow_self_approval": 1}
			for s, a, n, role, cond in TRANSITIONS
		],
	}
