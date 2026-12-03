# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Disciplinary Case form and status flow (ClickUp 14yr2e58rwt), committee decision and approval
rule (ClickUp 14yr2e58rwu).

Covered: create with evidence, every workflow step in order run by the allowed role, the optional
Suspended step, Reject back to the committee, Appeal after closing, steps refused to other roles
and skipped steps, field rules, who can see / edit a case; the committee decision (recorded only
in the hearing, required to submit, locked after), two-step approval: the employee's Reports To
then HR Manager (others refused, by action and by setting the status), HR Manager in one step when
there is no Reports To approver, reassigning step 1, approval stamps; warning / suspension letters
(ClickUp 14yr2e58rwv): only on an Approved case and only by HR, English and Arabic text, the
log, the PDF, and who can read issued letters; payroll (ClickUp 14yr2e58rww): salary hold and
reduction details checked at Submit for Approval, nothing in payroll before Apply Action, then a
submitted Salary Withholding / Additional Salary that the employee's next Salary Slip picks up;
suspension and cleared employee (ClickUp 14yr2e58rwx): Suspend holds the salary and suspends the
employee, Cleared + "Clear and Close" ends the hold (unrun periods dropped, withheld ones left to
release), shows the held amount and sets the employee back to Active; grievances and escalation
(ClickUp 14yr2e58rwy): a grievance on the case (raised by its employee, its conversation copied to
the case timeline), due dates, and overdue cases escalating Reports To -> HR Manager -> Managing
Director with bell / email / ToDo and read access.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_disciplinary_case

Nothing is kept: each test runs in a savepoint rolled back after it; letter PDFs written to disk
are deleted after the test.
"""

import os

import frappe
from frappe.model.workflow import WorkflowPermissionError, WorkflowTransitionError, apply_workflow
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, add_months, get_first_day, today

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc
from alantech_erp.tests.test_employee_notice_period import make_user
from alantech_erp.tests.test_employee_required import full_employee

DOCTYPE = dc.DOCTYPE
HR_USER = "_test-dc-hruser@example.com"
HR_MANAGER = "_test-dc-hrmanager@example.com"
INVESTIGATOR = "_test-dc-investigator@example.com"
OTHER_INVESTIGATOR = "_test-dc-investigator2@example.com"
SUBJECT = "_test-dc-subject@example.com"
COLLEAGUE = "_test-dc-colleague@example.com"
AUTHORITY = "_test-dc-authority@example.com"

REFUSED = (WorkflowTransitionError, WorkflowPermissionError, frappe.PermissionError)


class UnitTestDisciplinaryFlow(UnitTestCase):
	"""The workflow definition itself (no database)."""

	def next_states(self, state):
		return {n for s, _a, n, _r, _c in dc.TRANSITIONS if s == state}

	def test_status_options_match_workflow_states(self):
		options = frappe.get_meta(DOCTYPE).get_field("status").options.split("\n")
		self.assertEqual(options, [s for s, _r, _st in dc.STATES])

	def test_steps_in_order(self):
		self.assertEqual(self.next_states("Open"), {"Under Investigation"})
		self.assertEqual(self.next_states("Under Investigation"), {"Suspended", "Committee Hearing"})
		self.assertEqual(self.next_states("Suspended"), {"Committee Hearing"})
		self.assertEqual(self.next_states("Committee Hearing"), {"Decision Pending Approval"})
		self.assertEqual(
			self.next_states("Decision Pending Approval"), {"Pending HR Approval", "Approved", "Committee Hearing"}
		)
		self.assertEqual(self.next_states("Pending HR Approval"), {"Approved", "Committee Hearing"})
		self.assertEqual(self.next_states("Approved"), {"Action Applied", "Closed"})  # Closed: Cleared
		self.assertEqual(self.next_states("Action Applied"), {"Closed"})
		self.assertEqual(self.next_states("Closed"), {"Appealed"})
		self.assertEqual(self.next_states("Appealed"), {"Committee Hearing", "Closed"})

	def test_every_transition_has_a_role(self):
		for s, a, n, role, _c in dc.TRANSITIONS:
			self.assertTrue(role, f"{s} -{a}-> {n}")
		# approve / reject: only the case's approval authority, whatever other roles they hold
		deciding = {(s, a, n, r, c) for s, a, n, r, c in dc.TRANSITIONS if s in dc.PENDING_STATES}
		self.assertEqual(deciding, {
			# step 1: the Reports To approver, or HR Manager alone when there is none
			(dc.PENDING_APPROVAL, "Approve Decision", dc.PENDING_HR, "Employee", dc.IS_AUTHORITY),
			(dc.PENDING_APPROVAL, "Reject", "Committee Hearing", "Employee", dc.IS_AUTHORITY),
			(dc.PENDING_APPROVAL, "Approve Decision", dc.APPROVED, "HR Manager", dc.HR_ONLY),
			(dc.PENDING_APPROVAL, "Reject", "Committee Hearing", "HR Manager", dc.HR_ONLY),
			# step 2: HR Manager
			(dc.PENDING_HR, "Approve Decision", dc.APPROVED, "HR Manager", dc.NOT_STEP_ONE),
			(dc.PENDING_HR, "Reject", "Committee Hearing", "HR Manager", dc.NOT_STEP_ONE),
		})

	def test_decision_options(self):
		options = frappe.get_meta(DOCTYPE).get_field("decision").options.split("\n")
		self.assertEqual(options, ["", *dc.DECISIONS])
		self.assertEqual(
			dc.DECISIONS, ("No Action", "Warning", "Salary Reduction", "Salary Hold", "Dismissal", "Cleared")
		)


class IntegrationTestDisciplinaryCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		dc.execute()

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("dc_test")
		self.addCleanup(frappe.db.rollback, save_point="dc_test")
		self.addCleanup(frappe.set_user, "Administrator")
		self.subject = self.new_employee("dcsubject")
		self.colleague = self.foreign_employee("dccolleague")
		investigator = self.foreign_employee("dcinvestigator")
		other_investigator = self.foreign_employee("dcinvestigatortwo")
		authority = self.foreign_employee("dcauthority")
		make_user(HR_USER, ["HR User", "Employee"])
		make_user(HR_MANAGER, ["HR Manager", "HR User", "Employee"])
		# investigators are ordinary employees: no extra role
		make_user(INVESTIGATOR, ["Employee"], investigator)
		make_user(OTHER_INVESTIGATOR, ["Employee"], other_investigator)
		make_user(SUBJECT, ["Employee"], self.subject)
		make_user(COLLEAGUE, ["Employee"], self.colleague)
		make_user(AUTHORITY, ["Employee"], authority)
		# the employee's manager is the step 1 approver
		self.authority_employee = authority
		frappe.db.set_value("Employee", self.subject, "reports_to", authority)
		# as on the site: each employee's login is restricted to their own Employee record
		from frappe.permissions import add_user_permission

		for user, employee in ((INVESTIGATOR, investigator), (OTHER_INVESTIGATOR, other_investigator),
				(SUBJECT, self.subject), (COLLEAGUE, self.colleague), (AUTHORITY, authority)):
			add_user_permission("Employee", employee, user, ignore_permissions=True)

	# ------------------------------------------------------------------ helpers
	def new_employee(self, name, **changes):
		email = f"{name}-{frappe.generate_hash(length=6)}@example.com"
		return full_employee(first_name=name.title(), personal_email=email, **changes).insert(
			ignore_permissions=True
		).name

	def foreign_employee(self, name):
		"""Not Indian: no second Aadhaar / PAN needed (they must be unique)."""
		return self.new_employee(name, alt_nationality="United Arab Emirates", alt_aadhaar_number=None,
			pan_number=None)

	def new_case(self, investigator=INVESTIGATOR, as_user=HR_USER, **changes):
		frappe.set_user(as_user)
		values = {
			"doctype": DOCTYPE,
			"employee": self.subject,
			"incident_date": add_days(today(), -3),
			"description": "Left the site without permission.",
			"investigator": investigator,
		}
		values.update(changes)
		case = frappe.get_doc(values).insert()
		frappe.set_user("Administrator")
		return case.name

	def act(self, name, action, user):
		frappe.set_user(user)
		try:
			return apply_workflow(frappe.get_doc(DOCTYPE, name), action).status
		finally:
			frappe.set_user("Administrator")

	def status(self, name):
		return frappe.db.get_value(DOCTYPE, name, "status")

	def can(self, user, ptype, name):
		return frappe.has_permission(DOCTYPE, ptype, doc=frappe.get_doc(DOCTYPE, name), user=user)

	def record_decision(self, name, user=HR_USER, **values):
		frappe.set_user(user)
		try:
			case = frappe.get_doc(DOCTYPE, name)
			case.update({"decision": "Warning", "decision_reason": "Second absence this quarter.",
				"decided_on": today(), **values})
			case.save()
		finally:
			frappe.set_user("Administrator")

	def edit(self, name, user, **values):
		frappe.set_user(user)
		try:
			case = frappe.get_doc(DOCTYPE, name)
			case.update(values)
			case.save()
		finally:
			frappe.set_user("Administrator")

	def run_to(self, name, *steps):
		for action, user in steps:
			if action == "Record Decision":
				self.record_decision(name, user)
			else:
				self.act(name, action, user)

	TO_HEARING = (("Start Investigation", HR_USER), ("Refer to Committee", INVESTIGATOR))
	TO_PENDING = (*TO_HEARING, ("Record Decision", HR_USER), ("Submit for Approval", HR_MANAGER))
	TO_CLOSED = (
		*TO_PENDING,
		("Approve Decision", AUTHORITY),
		("Approve Decision", HR_MANAGER),
		("Apply Action", HR_MANAGER),
		("Close", HR_MANAGER),
	)

	# ------------------------------------------------------------------ create
	def test_create_with_evidence(self):
		name = self.new_case()
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual(case.status, "Open")
		self.assertTrue(name.startswith("DC-"))
		self.assertEqual(case.employee_name, frappe.db.get_value("Employee", self.subject, "employee_name"))
		inv = frappe.db.get_value("Employee", {"user_id": INVESTIGATOR}, ["name", "employee_name"], as_dict=True)
		self.assertEqual(case.investigator_employee, inv.name)
		self.assertEqual(case.investigator_name, f"{inv.employee_name} ({inv.name})")
		frappe.set_user(HR_USER)
		self.assertEqual(dc.get_investigator_details(INVESTIGATOR)["label"], case.investigator_name)
		self.assertEqual(dc.get_investigator_details(HR_USER), {})
		frappe.set_user("Administrator")

		frappe.set_user(HR_USER)
		file = frappe.get_doc(
			{"doctype": "File", "file_name": "cctv-note.txt", "content": b"camera 3, 14:05",
				"attached_to_doctype": DOCTYPE, "attached_to_name": name, "is_private": 1}
		).insert()
		case.append("evidence", {"file": file.file_url, "evidence_description": "CCTV note"})
		case.save()
		frappe.set_user("Administrator")
		case.reload()
		self.assertEqual(len(case.evidence), 1)
		self.assertEqual(case.evidence[0].file, file.file_url)
		self.assertEqual(str(case.evidence[0].added_on), today())

	# ------------------------------------------------------------------ flow
	def test_full_flow_in_order(self):
		name = self.new_case()
		expected = ["Under Investigation", "Committee Hearing", None, "Decision Pending Approval",
			"Pending HR Approval", "Approved", "Action Applied", "Closed"]
		for (action, user), state in zip(self.TO_CLOSED, expected, strict=True):
			if action == "Record Decision":
				self.record_decision(name, user)
			else:
				self.assertEqual(self.act(name, action, user), state, action)
		self.assertEqual(self.act(name, "Appeal", HR_MANAGER), "Appealed")
		self.assertEqual(self.act(name, "Reopen Hearing", HR_MANAGER), "Committee Hearing")

	def test_optional_suspension(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.edit(name, HR_MANAGER, suspended_from=today(), suspension_hold_cycles=1)
		self.assertEqual(self.act(name, "Suspend", HR_MANAGER), "Suspended")
		self.assertEqual(self.act(name, "Refer to Committee", INVESTIGATOR), "Committee Hearing")

	def test_rejected_goes_back_to_committee(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)
		self.edit(name, AUTHORITY, approval_remarks="Warning is too light for a repeat.")
		self.assertEqual(self.act(name, "Reject", AUTHORITY), "Committee Hearing")
		comments = frappe.get_all("Comment", filters={"reference_doctype": DOCTYPE, "reference_name": name,
			"comment_type": "Comment"}, pluck="content")
		self.assertTrue(any("Warning is too light" in c for c in comments), comments)
		# the committee changes its decision and submits again: a fresh approval round
		self.record_decision(name, HR_USER, decision="Dismissal")
		self.act(name, "Submit for Approval", HR_MANAGER)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertFalse(case.approval_remarks)
		self.assertEqual(self.act(name, "Approve Decision", AUTHORITY), dc.PENDING_HR)
		# HR Manager rejects at step 2: back to the committee as well
		self.edit(name, HR_MANAGER, approval_remarks="Needs a hearing record.")
		self.assertEqual(self.act(name, "Reject", HR_MANAGER), "Committee Hearing")
		case = frappe.get_doc(DOCTYPE, name)
		self.assertFalse(case.manager_approved_on)

	def test_appeal_can_be_closed(self):
		name = self.new_case()
		self.run_to(name, *self.TO_CLOSED, ("Appeal", HR_MANAGER))
		self.assertEqual(self.act(name, "Close", HR_MANAGER), "Closed")

	# ------------------------------------------------------------------ refused steps
	def test_investigation_needs_an_investigator(self):
		name = self.new_case()
		frappe.db.set_value(DOCTYPE, name, "investigator", None)
		with self.assertRaises(WorkflowTransitionError):
			self.act(name, "Start Investigation", HR_USER)
		self.assertEqual(self.status(name), "Open")

	def test_steps_cannot_be_skipped(self):
		name = self.new_case()
		frappe.set_user(HR_MANAGER)
		case = frappe.get_doc(DOCTYPE, name)
		case.status = "Committee Hearing"
		with self.assertRaises(WorkflowPermissionError):
			case.save()
		frappe.set_user("Administrator")
		with self.assertRaises(WorkflowTransitionError):
			self.act(name, "Approve Decision", HR_MANAGER)
		self.assertEqual(self.status(name), "Open")

	def test_hr_user_cannot_suspend_or_approve(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		with self.assertRaises(REFUSED):
			self.act(name, "Suspend", HR_USER)
		self.run_to(name, ("Refer to Committee", INVESTIGATOR), ("Record Decision", HR_USER))
		with self.assertRaises(REFUSED):
			self.act(name, "Submit for Approval", HR_USER)
		self.act(name, "Submit for Approval", HR_MANAGER)
		for action in ("Approve Decision", "Reject"):
			with self.assertRaises(REFUSED):
				self.act(name, action, HR_USER)
		self.assertEqual(self.status(name), "Decision Pending Approval")

	def test_investigator_limits(self):
		name = self.new_case()
		with self.assertRaises(REFUSED):  # HR starts the investigation
			self.act(name, "Start Investigation", INVESTIGATOR)
		self.act(name, "Start Investigation", HR_USER)
		with self.assertRaises(REFUSED):  # not their case
			self.act(name, "Refer to Committee", OTHER_INVESTIGATOR)
		with self.assertRaises(REFUSED):
			self.act(name, "Suspend", INVESTIGATOR)
		self.act(name, "Refer to Committee", INVESTIGATOR)
		self.record_decision(name)
		self.act(name, "Submit for Approval", HR_MANAGER)
		with self.assertRaises(REFUSED):
			self.act(name, "Approve Decision", INVESTIGATOR)

	def test_employee_cannot_move_own_case(self):
		name = self.new_case()
		with self.assertRaises(REFUSED):
			self.act(name, "Start Investigation", SUBJECT)

	# ------------------------------------------------------------------ fields
	def test_incident_date_not_in_future(self):
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.new_case(incident_date=add_days(today(), 1))

	def test_investigator_must_be_an_active_employee(self):
		with self.assertRaises(dc.DisciplinaryCaseError):  # a user with no employee record
			self.new_case(investigator=HR_USER)
		frappe.db.set_value("Employee", {"user_id": OTHER_INVESTIGATOR}, "status", "Left")
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.new_case(investigator=OTHER_INVESTIGATOR)

	def test_investigator_list_shows_employees(self):
		def listed(txt="", employee=None):
			rows = dc.investigator_query("User", txt, "name", 0, 500, {"employee": employee} if employee else {})
			return {r[0]: r for r in rows}

		names = listed("dcinvestigator")
		self.assertIn(INVESTIGATOR, names)
		self.assertIn(OTHER_INVESTIGATOR, names)
		self.assertEqual(names[INVESTIGATOR][1], frappe.db.get_value("Employee", {"user_id": INVESTIGATOR}, "employee_name"))
		self.assertIn(SUBJECT, listed("dcsubject"))
		self.assertNotIn(SUBJECT, listed("dcsubject", employee=self.subject))  # not on their own case
		self.assertNotIn(HR_USER, listed("_test-dc-hruser"))  # no employee record

	def test_employee_cannot_investigate_own_case(self):
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.new_case(investigator=SUBJECT)

	def test_investigator_edits_findings_not_assignment(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		frappe.set_user(INVESTIGATOR)
		case = frappe.get_doc(DOCTYPE, name)
		case.description += "<p>Findings: confirmed by two witnesses.</p>"
		case.save()
		case.investigator = OTHER_INVESTIGATOR
		with self.assertRaises(frappe.PermissionError):
			case.save()
		frappe.set_user("Administrator")

	# ------------------------------------------------------------------ visibility
	def test_who_sees_an_open_case(self):
		name = self.new_case()
		self.assertTrue(self.can(HR_USER, "write", name))
		self.assertTrue(self.can(HR_MANAGER, "write", name))
		self.assertTrue(self.can(INVESTIGATOR, "write", name))
		for user in (OTHER_INVESTIGATOR, SUBJECT, COLLEAGUE):
			self.assertFalse(self.can(user, "read", name), user)
			frappe.set_user(user)
			self.assertNotIn(name, frappe.get_list(DOCTYPE, pluck="name"), user)
			frappe.set_user("Administrator")

	def test_investigator_read_only_after_investigation(self):
		name = self.new_case()
		self.run_to(name, *self.TO_CLOSED[:2])
		self.assertTrue(self.can(INVESTIGATOR, "read", name))
		self.assertFalse(self.can(INVESTIGATOR, "write", name))

	def test_employee_sees_own_case_only_when_closed(self):
		name = self.new_case()
		self.run_to(name, *self.TO_CLOSED[:-1])
		self.assertFalse(self.can(SUBJECT, "read", name))
		self.act(name, "Close", HR_MANAGER)
		self.assertTrue(self.can(SUBJECT, "read", name))
		self.assertFalse(self.can(SUBJECT, "write", name))
		self.assertFalse(self.can(COLLEAGUE, "read", name))
		frappe.set_user(SUBJECT)
		self.assertIn(name, frappe.get_list(DOCTYPE, pluck="name"))
		frappe.set_user(COLLEAGUE)
		self.assertNotIn(name, frappe.get_list(DOCTYPE, pluck="name"))

	def test_hr_user_cannot_see_own_case(self):
		frappe.db.set_value("Employee", self.colleague, "user_id", HR_USER)
		name = self.new_case(as_user=HR_MANAGER, employee=self.colleague)
		self.assertFalse(self.can(HR_USER, "read", name))
		frappe.set_user(HR_USER)
		self.assertNotIn(name, frappe.get_list(DOCTYPE, pluck="name"))
		self.assertIn(self.new_case(), frappe.get_list(DOCTYPE, pluck="name"))

	# ------------------------------------------------------------------ committee decision (14yr2e58rwu)
	def test_decision_recorded_only_in_hearing(self):
		name = self.new_case()
		with self.assertRaises(dc.DisciplinaryCaseError):  # Open
			self.record_decision(name)
		self.run_to(name, *self.TO_HEARING)
		self.record_decision(name)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual((case.decision, str(case.decided_on)), ("Warning", today()))
		self.act(name, "Submit for Approval", HR_MANAGER)
		with self.assertRaises(dc.DisciplinaryCaseError):  # pending approval
			self.record_decision(name, HR_MANAGER, decision="Dismissal")
		self.run_to(name, ("Approve Decision", AUTHORITY), ("Approve Decision", HR_MANAGER))
		with self.assertRaises(dc.DisciplinaryCaseError):  # approved
			self.record_decision(name, HR_MANAGER, decision="No Action")
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "decision"), "Warning")

	def test_submit_needs_decision(self):
		name = self.new_case()
		self.run_to(name, *self.TO_HEARING)
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name, decision_reason="")
		with self.assertRaises(dc.DisciplinaryCaseError):  # no reason
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name)
		self.assertEqual(self.act(name, "Submit for Approval", HR_MANAGER), dc.PENDING_APPROVAL)

	def test_decided_on_dates(self):
		name = self.new_case()
		self.run_to(name, *self.TO_HEARING)
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.record_decision(name, decided_on=add_days(today(), 1))
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.record_decision(name, decided_on=add_days(today(), -10))  # before the incident

	# ------------------------------------------------------------------ approval: Reports To, then HR Manager
	def test_reports_to_then_hr_manager(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)
		# step 1: only the Reports To approver
		for user in (HR_MANAGER, HR_USER, INVESTIGATOR, COLLEAGUE):
			for action in ("Approve Decision", "Reject"):
				with self.assertRaises(REFUSED, msg=f"{user} {action}"):
					self.act(name, action, user)
		frappe.set_user(HR_MANAGER)  # setting the status by hand is a permission error too
		case = frappe.get_doc(DOCTYPE, name)
		case.status = dc.PENDING_HR
		with self.assertRaises(frappe.PermissionError):
			case.save()
		frappe.set_user("Administrator")
		self.assertEqual(self.status(name), dc.PENDING_APPROVAL)

		self.assertEqual(self.act(name, "Approve Decision", AUTHORITY), dc.PENDING_HR)
		self.assertTrue(frappe.db.get_value(DOCTYPE, name, "manager_approved_on"))
		# step 2: only HR Manager
		for user in (AUTHORITY, HR_USER, INVESTIGATOR):
			for action in ("Approve Decision", "Reject"):
				with self.assertRaises(REFUSED, msg=f"{user} {action}"):
					self.act(name, action, user)
		self.assertEqual(self.act(name, "Approve Decision", HR_MANAGER), dc.APPROVED)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual(case.approved_by, HR_MANAGER)
		self.assertTrue(case.approved_on)

	def test_approver_follows_reports_to(self):
		name = self.new_case()
		case = frappe.get_doc(DOCTYPE, name)
		emp = frappe.db.get_value("Employee", self.authority_employee, "employee_name")
		self.assertEqual(case.approval_authority, AUTHORITY)
		self.assertEqual(case.approval_authority_name, f"{emp} ({self.authority_employee})")
		self.assertEqual(case.approval_authority_employee, self.authority_employee)
		# typed by hand before submission: the server puts Reports To back
		self.edit(name, HR_MANAGER, approval_authority=COLLEAGUE)
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "approval_authority"), AUTHORITY)
		# Reports To changes before submission: the approver follows
		self.run_to(name, *self.TO_HEARING, ("Record Decision", HR_USER))
		frappe.db.set_value("Employee", self.subject, "reports_to", self.colleague)
		self.act(name, "Submit for Approval", HR_MANAGER)
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "approval_authority"), COLLEAGUE)
		# ... and is fixed once submitted
		frappe.db.set_value("Employee", self.subject, "reports_to", self.authority_employee)
		self.edit(name, HR_MANAGER, approval_remarks="Checked.")
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "approval_authority"), COLLEAGUE)
		self.assertEqual(self.act(name, "Approve Decision", COLLEAGUE), dc.PENDING_HR)

	def test_hr_manager_alone_without_reports_to(self):
		frappe.db.set_value("Employee", self.subject, "reports_to", None)
		name = self.new_case()
		self.assertFalse(frappe.db.get_value(DOCTYPE, name, "approval_authority"))
		self.run_to(name, *self.TO_PENDING)
		with self.assertRaises(REFUSED):
			self.act(name, "Approve Decision", HR_USER)
		self.assertEqual(self.act(name, "Approve Decision", HR_MANAGER), dc.APPROVED)

	def test_hr_manager_alone_when_manager_is_the_hr_manager(self):
		from alantech_erp.setup.approvers import hr_manager_user

		hr_employee = frappe.db.get_value("Employee", {"user_id": hr_manager_user()})
		if not hr_employee:
			self.skipTest("no active HR Manager employee on this site")
		frappe.db.set_value("Employee", self.subject, "reports_to", hr_employee)
		name = self.new_case()
		self.assertFalse(frappe.db.get_value(DOCTYPE, name, "approval_authority"))  # no double approval
		self.run_to(name, *self.TO_PENDING)
		self.assertEqual(self.act(name, "Reject", HR_MANAGER), "Committee Hearing")

	def test_manager_with_hr_role_approves_step_one_only(self):
		"""e.g. the Managing Director: holds the HR Manager role, is not the HR Manager."""
		make_user(AUTHORITY, ["Employee", "HR Manager"], self.authority_employee)
		name = self.new_case()
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "approval_authority"), AUTHORITY)
		self.run_to(name, *self.TO_PENDING)
		self.assertEqual(self.act(name, "Approve Decision", AUTHORITY), dc.PENDING_HR)
		for action in ("Approve Decision", "Reject"):
			with self.assertRaises(REFUSED):
				self.act(name, action, AUTHORITY)
		self.assertEqual(self.act(name, "Approve Decision", HR_MANAGER), dc.APPROVED)

	def test_approver_access(self):
		name = self.new_case()
		self.run_to(name, *self.TO_HEARING)
		self.assertTrue(self.can(AUTHORITY, "read", name))
		self.assertFalse(self.can(AUTHORITY, "write", name))
		frappe.set_user(AUTHORITY)
		self.assertIn(name, frappe.get_list(DOCTYPE, pluck="name"))
		frappe.set_user("Administrator")
		self.run_to(name, ("Record Decision", HR_USER), ("Submit for Approval", HR_MANAGER))
		self.assertTrue(self.can(AUTHORITY, "write", name))
		self.edit(name, AUTHORITY, approval_remarks="Agreed.")
		with self.assertRaises(frappe.PermissionError):
			self.edit(name, AUTHORITY, description="Changed by the approver.")
		self.act(name, "Approve Decision", AUTHORITY)
		self.assertFalse(self.can(AUTHORITY, "write", name))
		self.assertTrue(self.can(AUTHORITY, "read", name))

	def test_hr_manager_reassigns_step_one(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)
		with self.assertRaises(dc.DisciplinaryCaseError):  # HR User may not
			self.edit(name, HR_USER, approval_authority=COLLEAGUE)
		make_user(HR_MANAGER, ["HR Manager", "HR User", "Employee"], self.foreign_employee("dchrmanager"))
		with self.assertRaises(frappe.PermissionError):  # nobody makes themselves the approver
			self.edit(name, HR_MANAGER, approval_authority=HR_MANAGER)
		self.edit(name, HR_MANAGER, approval_authority=COLLEAGUE)
		with self.assertRaises(REFUSED):
			self.act(name, "Approve Decision", AUTHORITY)
		self.assertEqual(self.act(name, "Approve Decision", COLLEAGUE), dc.PENDING_HR)
		with self.assertRaises(dc.DisciplinaryCaseError):  # locked once step 1 is done
			self.edit(name, HR_MANAGER, approval_authority=AUTHORITY)

	# ------------------------------------------------------------------ investigator from Reports To
	def test_investigator_defaults_to_reports_to(self):
		name = self.new_case(investigator=None)
		case = frappe.get_doc(DOCTYPE, name)
		emp = frappe.db.get_value("Employee", self.authority_employee, "employee_name")
		self.assertEqual(case.investigator, AUTHORITY)
		self.assertEqual(case.investigator_name, f"{emp} ({self.authority_employee})")
		frappe.set_user(HR_USER)
		self.assertEqual(dc.get_default_investigator(self.subject)["user"], AUTHORITY)
		frappe.set_user("Administrator")
		# HR may still pick someone else
		self.assertEqual(frappe.get_value(DOCTYPE, self.new_case(investigator=INVESTIGATOR), "investigator"),
			INVESTIGATOR)

	def test_investigator_falls_back_to_hr_manager(self):
		from alantech_erp.setup.approvers import hr_manager_user

		hr_user = hr_manager_user()
		if not hr_user:
			self.skipTest("no active HR Manager employee on this site")
		frappe.db.set_value("Employee", self.subject, "reports_to", None)
		self.assertEqual(frappe.db.get_value(DOCTYPE, self.new_case(investigator=None), "investigator"), hr_user)
		# a manager without an enabled login counts as no Reports To
		frappe.db.set_value("Employee", self.subject, "reports_to", self.authority_employee)
		frappe.db.set_value("User", AUTHORITY, "enabled", 0)
		self.assertEqual(dc.default_investigator(self.subject), hr_user)

	# ------------------------------------------------------------------ letters (14yr2e58rwv)
	def approved_case(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING, ("Approve Decision", AUTHORITY), ("Approve Decision", HR_MANAGER))
		return name

	def letter(self, name, template="Warning Letter", language="English", user=HR_USER):
		frappe.set_user(user)
		try:
			result = dc.generate_letter(name, template, language)
		finally:
			frappe.set_user("Administrator")
		path = frappe.get_doc("File", {"file_url": result["file_url"]}).get_full_path()
		self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
		return frappe.get_doc(dc.LETTER_LOG, result["name"]), path

	def test_starter_templates(self):
		dc.create_default_letter_templates()
		types = dict(frappe.get_all(dc.LETTER_TEMPLATE, fields=["name", "letter_type"], as_list=True))
		self.assertEqual(types.get("Warning Letter"), "Warning")
		self.assertEqual(types.get("Suspension Letter"), "Suspension")

	def test_letter_only_when_approved(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING, ("Approve Decision", AUTHORITY))  # Pending HR Approval
		frappe.set_user(HR_USER)
		with self.assertRaises(dc.DisciplinaryLetterError):
			dc.generate_letter(name, "Warning Letter", "English")
		frappe.set_user("Administrator")
		self.act(name, "Approve Decision", HR_MANAGER)
		self.letter(name)
		self.act(name, "Apply Action", HR_MANAGER)
		frappe.set_user(HR_USER)
		with self.assertRaises(dc.DisciplinaryLetterError):  # only while Approved
			dc.generate_letter(name, "Warning Letter", "English")
		frappe.set_user("Administrator")

	def test_letter_only_by_hr(self):
		name = self.approved_case()
		for user in (AUTHORITY, INVESTIGATOR, SUBJECT):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError, msg=user):
				dc.generate_letter(name, "Warning Letter", "English")
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists(dc.LETTER_LOG, {"case": name}))

	def test_english_letter_logged_with_pdf(self):
		name = self.approved_case()
		log, path = self.letter(name)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual((log.case, log.employee, log.template, log.letter_type, log.language),
			(name, self.subject, "Warning Letter", "Warning", "English"))
		self.assertEqual((str(log.date_issued), log.issued_by, log.decision), (today(), HR_USER, "Warning"))
		self.assertIn(case.employee_name, log.letter_html)
		self.assertIn("Warning", log.letter_html)
		self.assertIn(name, log.letter_html)
		self.assertNotIn("{{", log.letter_html)
		with open(path, "rb") as f:
			self.assertEqual(f.read(4), b"%PDF")
		self.assertTrue(log.file.endswith(".pdf"))
		comments = frappe.get_all("Comment", filters={"reference_doctype": DOCTYPE, "reference_name": name},
			pluck="content")
		self.assertTrue(any(log.name in c for c in comments))
		# the case's letters: a second letter adds a second log row
		self.letter(name, "Suspension Letter")
		self.assertEqual(frappe.db.count(dc.LETTER_LOG, {"case": name}), 2)

	def test_arabic_letter(self):
		name = self.approved_case()
		log, _path = self.letter(name, "Warning Letter", "Arabic")
		self.assertEqual(log.language, "Arabic")
		self.assertIn("إنذار", log.letter_html)  # the decision in Arabic
		self.assertIn("خطاب إنذار", log.letter_html)

	def test_language_without_text_refused(self):
		name = self.approved_case()
		frappe.get_doc({"doctype": dc.LETTER_TEMPLATE, "template_name": "_Test English Only",
			"letter_type": "Warning", "body_en": "<p>{{ doc.employee_name }}</p>"}).insert()
		frappe.set_user(HR_USER)
		with self.assertRaises(dc.DisciplinaryLetterError):
			dc.generate_letter(name, "_Test English Only", "Arabic")
		frappe.set_user("Administrator")

	def test_template_syntax_checked(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": dc.LETTER_TEMPLATE, "template_name": "_Test Broken",
				"letter_type": "Warning", "body_en": "<p>{{ doc.employee_name </p>"}).insert()

	def test_who_reads_letters(self):
		name = self.approved_case()
		log, _path = self.letter(name)
		self.assertTrue(frappe.has_permission(dc.LETTER_LOG, "read", doc=log, user=HR_USER))
		self.assertTrue(frappe.has_permission(dc.LETTER_LOG, "read", doc=log, user=AUTHORITY))
		self.assertFalse(frappe.has_permission(dc.LETTER_LOG, "write", doc=log, user=HR_MANAGER))  # a record
		self.assertFalse(frappe.has_permission(dc.LETTER_LOG, "read", doc=log, user=COLLEAGUE))
		self.assertFalse(frappe.has_permission(dc.LETTER_LOG, "read", doc=log, user=SUBJECT))  # not closed yet
		frappe.set_user(SUBJECT)
		self.assertNotIn(log.name, frappe.get_list(dc.LETTER_LOG, pluck="name"))
		frappe.set_user("Administrator")
		self.run_to(name, ("Apply Action", HR_MANAGER), ("Close", HR_MANAGER))
		self.assertTrue(frappe.has_permission(dc.LETTER_LOG, "read", doc=log, user=SUBJECT))
		frappe.set_user(SUBJECT)
		self.assertIn(log.name, frappe.get_list(dc.LETTER_LOG, pluck="name"))
		frappe.set_user(COLLEAGUE)
		self.assertNotIn(log.name, frappe.get_list(dc.LETTER_LOG, pluck="name"))
		frappe.set_user("Administrator")

	# ------------------------------------------------------------------ payroll (14yr2e58rww)
	def give_salary(self):
		"""A monthly structure (Basic 30000) assigned to the subject; rolled back with the test."""
		company = frappe.db.get_value("Employee", self.subject, "company")
		if not frappe.db.exists("Salary Component", "_Test DC Basic"):
			frappe.get_doc({"doctype": "Salary Component", "salary_component": "_Test DC Basic",
				"salary_component_abbr": "_TDCB", "type": "Earning", "depends_on_payment_days": 0}).insert()
		structure = frappe.new_doc("Salary Structure")
		structure.update({"company": company, "is_active": "Yes", "payroll_frequency": "Monthly",
			"currency": frappe.get_cached_value("Company", company, "default_currency")})
		structure.append("earnings", {"salary_component": "_Test DC Basic", "abbr": "_TDCB", "amount": 30000})
		structure.insert(set_name=f"_Test DC Structure {frappe.generate_hash(length=5)}")
		structure.submit()
		frappe.get_doc({"doctype": "Salary Structure Assignment", "employee": self.subject,
			"salary_structure": structure.name, "company": company,
			"currency": structure.currency, "from_date": get_first_day(add_months(today(), -2)), "base": 30000,
			"payroll_payable_account": frappe.get_cached_value("Company", company, "default_payroll_payable_account"),
		}).insert().submit()
		return structure.name

	def next_month(self):
		return get_first_day(add_months(today(), 1))

	def hearing_with(self, **decision):
		name = self.new_case()
		self.run_to(name, *self.TO_HEARING)
		self.record_decision(name, **decision)
		return name

	def approve(self, name):
		self.run_to(name, ("Submit for Approval", HR_MANAGER), ("Approve Decision", AUTHORITY),
			("Approve Decision", HR_MANAGER))

	def slip(self, structure, date):
		from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

		slip = make_salary_slip(structure, employee=self.subject, posting_date=date)
		slip.insert(ignore_permissions=True)
		return slip

	def test_hold_details_checked_at_submission(self):
		name = self.hearing_with(decision="Salary Hold")
		with self.assertRaises(dc.DisciplinaryCaseError):  # no from date
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name, decision="Salary Hold", salary_action_from=self.next_month(), hold_cycles=1)
		with self.assertRaises(dc.DisciplinaryCaseError):  # no salary structure
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.give_salary()
		self.assertEqual(self.act(name, "Submit for Approval", HR_MANAGER), dc.PENDING_APPROVAL)

	def test_hold_sent_to_payroll_on_apply_action(self):
		structure = self.give_salary()
		start = self.next_month()
		name = self.hearing_with(decision="Salary Hold", salary_action_from=start, hold_cycles=2)
		self.approve(name)
		# approved, not applied: nothing in payroll yet
		self.assertFalse(frappe.db.exists("Salary Withholding", {"employee": self.subject}))
		self.assertIsNone(self.slip(structure, start).salary_withholding)
		frappe.db.delete("Salary Slip", {"employee": self.subject})

		self.act(name, "Apply Action", HR_MANAGER)
		case = frappe.get_doc(DOCTYPE, name)
		withholding = frappe.get_doc("Salary Withholding", case.salary_withholding)
		self.assertEqual((withholding.docstatus, withholding.employee, str(withholding.from_date)),
			(1, self.subject, str(start)))
		self.assertEqual(len(withholding.cycles), 2)
		self.assertIn(name, withholding.reason_for_withholding_salary)
		# the next payroll run: the slip of that month is withheld
		self.assertEqual(self.slip(structure, start).salary_withholding, withholding.name)

	def test_reduction_sent_to_payroll_on_apply_action(self):
		structure = self.give_salary()
		start = self.next_month()
		name = self.hearing_with(decision="Salary Reduction", salary_action_from=start, reduction_amount=2500,
			deduction_component="Disciplinary Deduction")
		self.approve(name)
		self.assertFalse(frappe.db.exists("Additional Salary", {"employee": self.subject}))

		self.act(name, "Apply Action", HR_MANAGER)
		case = frappe.get_doc(DOCTYPE, name)
		addl = frappe.get_doc("Additional Salary", case.additional_salary)
		self.assertEqual((addl.docstatus, addl.salary_component, addl.amount, str(addl.payroll_date)),
			(1, "Disciplinary Deduction", 2500, str(start)))
		self.assertEqual((addl.ref_doctype, addl.ref_docname), (DOCTYPE, name))
		slip = self.slip(structure, start)
		deductions = {d.salary_component: d.amount for d in slip.deductions}
		self.assertEqual(deductions.get("Disciplinary Deduction"), 2500)
		# a slip of an earlier month is untouched
		frappe.db.delete("Salary Slip", {"employee": self.subject})
		earlier = self.slip(structure, today())
		self.assertNotIn("Disciplinary Deduction", {d.salary_component for d in earlier.deductions})

	def test_reduction_details_checked(self):
		self.give_salary()
		name = self.hearing_with(decision="Salary Reduction", salary_action_from=self.next_month(),
			reduction_amount=1000, deduction_component="_Test DC Basic")
		with self.assertRaises(dc.DisciplinaryCaseError):  # an earning is not a deduction
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name, decision="Salary Reduction", salary_action_from=self.next_month(),
			reduction_amount=0, deduction_component="Disciplinary Deduction")
		with self.assertRaises(dc.DisciplinaryCaseError):  # no amount
			self.act(name, "Submit for Approval", HR_MANAGER)

	def test_paid_period_refused(self):
		structure = self.give_salary()
		start = self.next_month()
		slip = self.slip(structure, start)
		frappe.db.set_value("Salary Slip", slip.name, "docstatus", 1)  # that month is paid
		name = self.hearing_with(decision="Salary Hold", salary_action_from=start, hold_cycles=1)
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.act(name, "Submit for Approval", HR_MANAGER)

	def test_salary_action_locked_and_cleared(self):
		self.give_salary()
		name = self.hearing_with(decision="Salary Reduction", salary_action_from=self.next_month(),
			reduction_amount=1000, deduction_component="Disciplinary Deduction")
		# another decision drops the reduction details
		self.record_decision(name, decision="Salary Hold", salary_action_from=self.next_month(), hold_cycles=1)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertFalse(case.reduction_amount or case.deduction_component)
		self.act(name, "Submit for Approval", HR_MANAGER)
		with self.assertRaises(dc.DisciplinaryCaseError):  # locked after the hearing
			self.edit(name, HR_MANAGER, hold_cycles=3)

	def test_other_decisions_send_nothing(self):
		name = self.approved_case()  # Warning
		self.act(name, "Apply Action", HR_MANAGER)
		self.assertFalse(frappe.db.exists("Salary Withholding", {"employee": self.subject}))
		self.assertFalse(frappe.db.exists("Additional Salary", {"employee": self.subject}))

	# ------------------------------------------------------------------ suspension / cleared (14yr2e58rwx)
	def suspend(self, name, start=None, cycles=1):
		self.edit(name, HR_MANAGER, suspended_from=start or today(), suspension_hold_cycles=cycles)
		self.act(name, "Suspend", HR_MANAGER)

	def clear(self, name, resumed_on=None):
		"""Suspended -> committee decides Cleared -> both approvals."""
		self.act(name, "Refer to Committee", INVESTIGATOR)
		self.record_decision(name, decision="Cleared", resumed_on=resumed_on or today())
		self.approve(name)

	def withheld_slip(self, structure, date):
		"""A slip of that month, taken as paid out of payroll (withheld)."""
		slip = self.slip(structure, date)
		frappe.db.set_value("Salary Slip", slip.name, "docstatus", 1)
		return slip

	def test_suspend_needs_details(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.act(name, "Suspend", HR_MANAGER)
		self.assertEqual(self.status(name), "Under Investigation")
		self.edit(name, HR_MANAGER, suspended_from=add_days(today(), -10), suspension_hold_cycles=1)
		with self.assertRaises(dc.DisciplinaryCaseError):  # before the incident (3 days ago)
			self.act(name, "Suspend", HR_MANAGER)

	def test_suspend_without_salary_structure(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name)
		self.assertEqual(frappe.db.get_value("Employee", self.subject, "status"), "Suspended")
		self.assertFalse(frappe.db.get_value(DOCTYPE, name, "suspension_withholding"))
		comments = frappe.get_all("Comment", filters={"reference_doctype": DOCTYPE, "reference_name": name},
			pluck="content")
		self.assertTrue(any("no salary to hold" in c for c in comments), comments)

	def test_suspend_holds_salary(self):
		structure = self.give_salary()
		start = get_first_day(today())
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name, start, cycles=3)
		self.assertEqual(frappe.db.get_value("Employee", self.subject, "status"), "Suspended")
		withholding = frappe.get_doc("Salary Withholding", frappe.db.get_value(DOCTYPE, name, "suspension_withholding"))
		self.assertEqual((withholding.docstatus, str(withholding.from_date), len(withholding.cycles)),
			(1, str(start), 3))
		self.assertEqual(self.slip(structure, start).salary_withholding, withholding.name)
		with self.assertRaises(dc.DisciplinaryCaseError):  # locked once suspended
			self.edit(name, HR_MANAGER, suspension_hold_cycles=6)

	def test_cleared_employee_back_and_held_salary_released(self):
		structure = self.give_salary()
		start = get_first_day(today())
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name, start, cycles=3)
		withheld = self.withheld_slip(structure, start)  # this month's payroll ran: withheld
		self.clear(name)
		with self.assertRaises(REFUSED):  # a Cleared decision is not "applied"
			self.act(name, "Apply Action", HR_MANAGER)
		self.assertEqual(self.act(name, "Clear and Close", HR_MANAGER), "Closed")

		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual((str(case.cleared_on), str(case.resumed_on)), (today(), today()))
		self.assertEqual(frappe.db.get_value("Employee", self.subject, "status"), "Active")
		self.assertEqual(case.held_salary_to_release, withheld.net_pay)
		self.assertGreater(case.held_salary_to_release, 0)
		withholding = frappe.get_doc("Salary Withholding", case.suspension_withholding)
		self.assertEqual(len(withholding.cycles), 1)  # the two later months are dropped
		self.assertEqual(withholding.cycles[0].name, withheld.salary_withholding_cycle)
		self.assertEqual(withholding.status, "Withheld")  # to release with the bank entry
		# next month's payroll pays normally
		self.assertIsNone(self.slip(structure, self.next_month()).salary_withholding)

	def test_cleared_before_any_payroll_cancels_hold(self):
		self.give_salary()
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name, get_first_day(today()), cycles=2)
		self.clear(name)
		self.act(name, "Clear and Close", HR_MANAGER)
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual(frappe.db.get_value("Salary Withholding", case.suspension_withholding, "docstatus"), 2)
		self.assertFalse(case.held_salary_to_release)
		self.assertEqual(frappe.db.get_value("Employee", self.subject, "status"), "Active")

	def test_clear_and_close_only_for_cleared(self):
		name = self.approved_case()  # Warning
		with self.assertRaises(REFUSED):
			self.act(name, "Clear and Close", HR_MANAGER)
		self.assertEqual(self.act(name, "Apply Action", HR_MANAGER), dc.ACTION_APPLIED)

	def test_resume_date_after_suspension(self):
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name, today())
		self.act(name, "Refer to Committee", INVESTIGATOR)
		self.record_decision(name, decision="Cleared", resumed_on=add_days(today(), -1))
		with self.assertRaises(dc.DisciplinaryCaseError):
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name, decision="Cleared", resumed_on=None)
		with self.assertRaises(dc.DisciplinaryCaseError):  # required
			self.act(name, "Submit for Approval", HR_MANAGER)

	def test_salary_hold_after_suspension_hold(self):
		self.give_salary()
		name = self.new_case()
		self.act(name, "Start Investigation", HR_USER)
		self.suspend(name, get_first_day(today()), cycles=1)
		self.act(name, "Refer to Committee", INVESTIGATOR)
		self.record_decision(name, decision="Salary Hold", salary_action_from=get_first_day(today()), hold_cycles=1)
		with self.assertRaises(dc.DisciplinaryCaseError):  # overlaps the suspension hold
			self.act(name, "Submit for Approval", HR_MANAGER)
		self.record_decision(name, decision="Salary Hold", salary_action_from=self.next_month(), hold_cycles=1)
		self.assertEqual(self.act(name, "Submit for Approval", HR_MANAGER), dc.PENDING_APPROVAL)

	# ------------------------------------------------------------------ grievances (14yr2e58rwy)
	def grievance(self, case, user=SUBJECT, employee=None, **values):
		from alantech_erp.alantech.doctype.disciplinary_case import grievance as gr

		gr.execute()
		frappe.set_user(user)
		try:
			doc = frappe.get_doc({"doctype": "Employee Grievance", "subject": "Unfair hearing",
				"raised_by": employee or self.subject, "date": today(), "status": "Open",
				"description": "I was not heard.", "alt_disciplinary_case": case, **values}).insert()
		finally:
			frappe.set_user("Administrator")
		return doc

	def case_comments(self, name):
		return frappe.get_all("Comment", filters={"reference_doctype": DOCTYPE, "reference_name": name,
			"comment_type": "Comment"}, pluck="content")

	def test_employee_raises_grievance_on_case(self):
		name = self.new_case()
		self.assertFalse(self.can(SUBJECT, "read", name))  # the case itself is still hidden
		frappe.set_user(SUBJECT)
		from alantech_erp.alantech.doctype.disciplinary_case import grievance as gr

		self.assertIn(name, [r[0] for r in gr.case_query("Disciplinary Case", "", "name", 0, 20, {})])
		frappe.set_user("Administrator")
		doc = self.grievance(name)
		self.assertEqual((doc.grievance_against_party, doc.grievance_against, doc.grievance_type),
			(DOCTYPE, name, "Disciplinary"))
		# on the case: Connections and the timeline
		self.assertEqual(frappe.get_all("Employee Grievance", filters={"alt_disciplinary_case": name},
			pluck="name"), [doc.name])
		self.assertTrue(any(doc.name in c and "Unfair hearing" in c for c in self.case_comments(name)))

	def test_grievance_conversation_kept_on_case(self):
		name = self.new_case()
		doc = self.grievance(name)
		frappe.set_user(HR_USER)
		doc.reload()
		doc.add_comment("Comment", "We will review the hearing notes.")
		doc.status = "Investigated"
		doc.save()
		frappe.set_user("Administrator")
		comments = self.case_comments(name)
		self.assertTrue(any("We will review the hearing notes." in c for c in comments), comments)
		self.assertTrue(any("Investigated" in c for c in comments), comments)

	def test_grievance_only_by_case_employee(self):
		name = self.new_case()
		from alantech_erp.alantech.doctype.disciplinary_case.grievance import GrievanceError

		with self.assertRaises(GrievanceError):
			self.grievance(name, user=HR_USER, employee=self.colleague)
		# HR may enter it for the employee
		self.assertEqual(self.grievance(name, user=HR_USER).raised_by, self.subject)
		# a colleague's picker does not show the case
		frappe.set_user(COLLEAGUE)
		from alantech_erp.alantech.doctype.disciplinary_case import grievance as gr

		self.assertNotIn(name, [r[0] for r in gr.case_query("Disciplinary Case", "", "name", 0, 20, {})])
		frappe.set_user("Administrator")

	# ------------------------------------------------------------------ escalation (14yr2e58rwy)
	def overdue(self, name):
		frappe.db.set_value(DOCTYPE, name, "escalation_due_date", add_days(today(), -1))

	def escalate(self, name):
		from alantech_erp.alantech.doctype.disciplinary_case import escalation as esc

		self.assertIn(name, esc.overdue_cases())
		esc.escalate(frappe.get_doc(DOCTYPE, name))
		return frappe.get_doc(DOCTYPE, name)

	def test_due_date_per_status(self):
		from alantech_erp.alantech.doctype.disciplinary_case import escalation as esc

		frappe.db.set_single_value("HR Settings", esc.DUE_DAYS_FIELD, 3)
		name = self.new_case()
		self.assertEqual(str(frappe.db.get_value(DOCTYPE, name, "escalation_due_date")), add_days(today(), 3))
		self.overdue(name)
		self.escalate(name)
		self.act(name, "Start Investigation", HR_USER)  # moving on: new due date, escalation cleared
		case = frappe.get_doc(DOCTYPE, name)
		self.assertEqual((str(case.escalation_due_date), case.escalation_level, case.escalated_to),
			(add_days(today(), 3), None, None))
		self.assertNotIn(name, esc.overdue_cases())

	def test_overdue_case_escalates_up_the_chain(self):
		from alantech_erp.alantech.doctype.disciplinary_case import escalation as esc
		from alantech_erp.setup.approvers import hr_manager_user

		name = self.new_case(investigator=INVESTIGATOR)
		# level 1: the employee's Reports To
		self.overdue(name)
		case = self.escalate(name)
		self.assertEqual((case.escalation_level, case.escalated_to), (esc.LEVELS[0], AUTHORITY))
		self.assertEqual(str(case.escalation_due_date), add_days(today(), esc.due_days()))
		self.assertTrue(frappe.db.exists("ToDo", {"allocated_to": AUTHORITY, "reference_type": DOCTYPE,
			"reference_name": name, "status": "Open"}))
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": AUTHORITY, "document_name": name}))
		self.assertTrue(self.can(AUTHORITY, "read", name))
		self.assertFalse(self.can(AUTHORITY, "write", name))
		# level 2: the HR Manager; level 3: the Managing Director
		hr_user, md_user = hr_manager_user(), esc.managing_director_user()
		if not (hr_user and md_user):
			self.skipTest("no HR Manager / Managing Director employee on this site")
		self.overdue(name)
		case = self.escalate(name)
		self.assertEqual((case.escalation_level, case.escalated_to), (esc.LEVELS[1], hr_user))
		self.overdue(name)
		case = self.escalate(name)
		self.assertEqual((case.escalation_level, case.escalated_to), (esc.LEVELS[2], md_user))
		# past the top: the same person is reminded, no second open ToDo
		self.overdue(name)
		case = self.escalate(name)
		self.assertEqual((case.escalation_level, case.escalated_to), (esc.LEVELS[2], md_user))
		self.assertEqual(frappe.db.count("ToDo", {"allocated_to": md_user, "reference_name": name,
			"status": "Open"}), 1)

	def test_level_one_skipped_when_case_waits_for_reports_to(self):
		from alantech_erp.alantech.doctype.disciplinary_case import escalation as esc

		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)  # waiting for the Reports To approver (AUTHORITY)
		self.overdue(name)
		case = self.escalate(name)
		self.assertEqual(case.escalation_level, esc.LEVELS[1])
		self.assertNotEqual(case.escalated_to, AUTHORITY)

	def test_closed_case_not_escalated(self):
		from alantech_erp.alantech.doctype.disciplinary_case import escalation as esc

		name = self.approved_case()
		self.run_to(name, ("Apply Action", HR_MANAGER), ("Close", HR_MANAGER))
		self.assertFalse(frappe.db.get_value(DOCTYPE, name, "escalation_due_date"))
		frappe.db.set_value(DOCTYPE, name, "escalation_due_date", add_days(today(), -1))
		self.assertNotIn(name, esc.overdue_cases())

	# ------------------------------------------------------------------ notifications
	def notified(self, user, name, text=None):
		subjects = frappe.get_all("Notification Log", filters={"for_user": user, "document_type": DOCTYPE,
			"document_name": name}, pluck="subject")
		return [x for x in subjects if not text or text in x]

	def test_notifications_follow_the_case(self):
		name = self.new_case()
		self.assertTrue(self.notified(INVESTIGATOR, name, "investigator"))
		self.assertFalse(self.notified(HR_USER, name))  # who made the change is not told
		self.run_to(name, ("Start Investigation", HR_USER), ("Refer to Committee", INVESTIGATOR))
		self.assertTrue(self.notified(HR_MANAGER, name, "committee hearing"))
		self.run_to(name, ("Record Decision", HR_USER), ("Submit for Approval", HR_MANAGER))
		self.assertTrue(self.notified(AUTHORITY, name, "waiting for your approval"))
		self.act(name, "Approve Decision", AUTHORITY)
		self.assertTrue(self.notified(HR_MANAGER, name, "HR Manager approval"))
		self.assertFalse(self.notified(AUTHORITY, name, "HR Manager approval"))
		self.act(name, "Approve Decision", HR_MANAGER)
		from alantech_erp.setup.approvers import hr_manager_user

		if hr_manager_user():  # another HR Manager is told the decision is approved
			self.assertTrue(self.notified(hr_manager_user(), name, "approved"))
		# the employee hears nothing until the case is closed
		self.assertFalse(self.notified(SUBJECT, name))
		self.run_to(name, ("Apply Action", HR_MANAGER), ("Close", HR_MANAGER))
		self.assertTrue(self.notified(SUBJECT, name, "closed"))

	def test_rejection_notifies_committee_with_remarks(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)
		self.edit(name, AUTHORITY, approval_remarks="Hearing notes missing.")
		self.act(name, "Reject", AUTHORITY)
		logs = frappe.get_all("Notification Log", filters={"for_user": HR_MANAGER, "document_name": name,
			"subject": ["like", "%rejected%"]}, pluck="email_content")
		self.assertTrue(logs)
		self.assertIn("Hearing notes missing.", logs[0])

	def test_reassigned_approver_notified(self):
		name = self.new_case()
		self.run_to(name, *self.TO_PENDING)
		self.edit(name, HR_MANAGER, approval_authority=COLLEAGUE)
		self.assertTrue(self.notified(COLLEAGUE, name, "waiting for your approval"))
