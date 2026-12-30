# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Uniform Reissue Request: employee request + HR direct issue, reason mandatory (ClickUp 14yr2e590xt).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.alantech.doctype.uniform_reissue_request.test_uniform_reissue_request

Unit: the doctype, the Source field, the deduction rule (days since the last issue, service below the minimum).
Integration, with an active employee who has a Salary Structure Assignment and no salary slip this month
(skipped when there is none): reason mandatory; Draft -> Pending -> Approved / Rejected; only an Approved
request is issued, the issue sets it to Issued (stock ledger) and its cancel back to Approved; "Stock not
available"; Direct issue needs a reason; a deducted reissue makes an Additional Salary, cancelled with it;
an employee sees and edits only their own requests and cannot approve.
Data: the test items and stock are made in setUpClass; each test runs in a savepoint that is rolled back.
"""

from unittest.mock import patch

import frappe
from erpnext.accounts.utils import get_fiscal_year
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_days, add_months, add_years, flt, get_first_day, nowdate

from alantech_erp.alantech.doctype.employee_uniform_issue.test_employee_uniform_issue import make_item, make_item_group
from alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction import COMPONENT
from alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request import (
	APPROVED, DIRECT, DRAFT, FIXED, FROM_REQUEST, ISSUED, PENDING, REASONS, REGULAR, REJECTED,
	UniformReissueError, get_deduction_estimate, get_permission_query_conditions, make_uniform_issue,
	get_employee_requests, reissue_deduction, request_uniform,
)

IGNORE_TEST_RECORD_DEPENDENCIES = [
	"Employee", "Company", "Department", "Designation", "User", "Employee Uniform Issue", "Warehouse", "Item",
	"Item Group", "Stock Entry",
]

DOCTYPE = "Uniform Reissue Request"
ISSUE = "Employee Uniform Issue"
SETTINGS = "Uniform Issue Settings"
GROUP = "_Test Reissue Uniforms"
SHIRT = "_TEST-REISSUE-SHIRT"
RATE = 300
STOCK_BALANCE = "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.get_stock_balance"
REQUEST_STOCK = "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.get_stock_balance"


class UnitTestUniformReissueRequest(UnitTestCase):
	def test_doctype(self):
		meta = frappe.get_meta(DOCTYPE)
		self.assertFalse(meta.is_submittable)
		self.assertEqual(meta.get_field("status").options.split("\n"), [DRAFT, PENDING, APPROVED, REJECTED, ISSUED])
		self.assertEqual(meta.get_field("reason").options.split("\n")[1:], list(REASONS))
		for field in ("employee", "uniform_item", "reason", "reason_detail"):
			self.assertTrue(meta.get_field(field).reqd, field)
		self.assertEqual(meta.get_field("photo").fieldtype, "Attach Image")
		self.assertFalse(meta.get_field("photo").reqd)
		perms = {p.role: p for p in meta.permissions}
		self.assertTrue(perms["Employee"].create)
		self.assertTrue(perms["HR Manager"].write)
		self.assertFalse(perms["Stock User"].write)

	def test_issue_source(self):
		meta = frappe.get_meta(ISSUE)
		self.assertEqual(meta.get_field("source").options.split("\n"), [REGULAR, FROM_REQUEST, DIRECT])
		self.assertEqual(meta.get_field("source").default, REGULAR)
		self.assertEqual(meta.get_field("uniform_reissue_request").options, DOCTYPE)


class IntegrationTestUniformReissueRequest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		with_salary = frappe.get_all("Salary Structure Assignment",
			filters={"docstatus": 1, "from_date": ["<=", get_first_day(nowdate())]}, pluck="employee")
		employees = frappe.get_all("Employee", filters={"status": "Active", "name": ["in", with_salary or [""]]},
			fields=["name", "company"], order_by="creation")
		employees = [e for e in employees if not frappe.db.exists("Salary Slip", {"employee": e.name, "docstatus": 1,
			"end_date": [">=", nowdate()]})]
		if not employees:
			raise cls.skipTest(cls, "Need an active employee with a Salary Structure Assignment and no slip this month")
		cls.employee, cls.company = employees[0].name, employees[0].company
		cls.other = frappe.db.get_value("Employee", {"status": "Active", "name": ["!=", cls.employee],
			"company": cls.company}, "name")
		cls.warehouse = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 0, "disabled": 0}, "name")
		cls.expense_account = frappe.db.get_value(
			"Account", {"company": cls.company, "root_type": "Expense", "is_group": 0, "disabled": 0}, "name")
		make_item_group(GROUP)
		make_item(SHIRT, GROUP, valuation_rate=RATE)
		receipt = frappe.get_doc({
			"doctype": "Stock Entry", "stock_entry_type": "Material Receipt", "company": cls.company,
			"posting_date": get_fiscal_year(nowdate(), company=cls.company)[1], "set_posting_time": 1,
			"items": [{"item_code": SHIRT, "qty": 50, "basic_rate": RATE, "t_warehouse": cls.warehouse}],
		})
		receipt.insert(ignore_permissions=True)
		receipt.submit()

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("uniform_reissue")
		self.addCleanup(frappe.db.rollback, save_point="uniform_reissue")
		self.addCleanup(frappe.clear_document_cache, SETTINGS, SETTINGS)
		self.addCleanup(frappe.set_user, "Administrator")
		self.settings()
		# joined long ago unless a test says otherwise: only the days rule applies
		frappe.db.set_value("Employee", self.employee, "date_of_joining", add_years(nowdate(), -5))

	def settings(self, days=365, months=12, rule="Full Uniform Value", fixed=0):
		frappe.db.set_single_value(SETTINGS, {
			"uniform_item_group": GROUP, "default_source_warehouse": self.warehouse, "default_cost_center": None,
			"uniform_expense_account": self.expense_account, "reissue_warning_days": 0,
			"reissue_deduction_days": days, "reissue_min_service_months": months,
			"reissue_service_deduction_rule": rule, "reissue_service_fixed_amount": fixed,
		})
		frappe.clear_document_cache(SETTINGS, SETTINGS)

	def past_issue(self, issue_date, employee=None):
		"""A submitted issue of SHIRT on issue_date (written directly: only its date matters here)."""
		doc = frappe.get_doc({"doctype": ISSUE, "naming_series": "EUI-.YYYY.-.#####", "source": REGULAR,
			"employee": employee or self.employee, "company": self.company, "issue_date": issue_date,
			"total_qty": 1, "total_amount": RATE, "docstatus": 1})
		doc.set_new_name()
		doc.db_insert()
		frappe.get_doc({"doctype": "Employee Uniform Issue Item", "parent": doc.name, "parenttype": ISSUE,
			"parentfield": "items", "idx": 1, "item_code": SHIRT, "qty": 1, "rate": RATE, "amount": RATE,
			"docstatus": 1}).db_insert()
		return doc.name

	def request(self, **values):
		doc = frappe.get_doc({"doctype": DOCTYPE, "employee": self.employee, "uniform_item": SHIRT, "qty": 1,
			"reason": "Torn", "reason_detail": "Sleeve torn at work.", **values})
		doc.insert()
		return doc

	def approved(self, **values):
		doc = self.request(**values)
		doc.send_for_approval()
		doc.approve()
		doc.reload()
		return doc

	def direct(self, **values):
		doc = frappe.get_doc({"doctype": ISSUE, "employee": self.employee, "company": self.company, "source": DIRECT,
			"source_warehouse": self.warehouse, "reissue_reason": "Damage", "reason_detail": "Burnt at welding bay.",
			"items": [{"item_code": SHIRT, "qty": 1}], **values})
		return doc

	# --- rules -----------------------------------------------------------------------------------
	def test_reason_mandatory(self):
		for values, message in (({"reason": None}, "Reason is mandatory"), ({"reason_detail": "  "}, "Reason in Detail is mandatory")):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError) as ctx:
				self.request(**values)
			self.assertIn(message, str(ctx.exception))

	def test_deduction_days_rule(self):
		self.past_issue(add_days(nowdate(), -100))
		result = reissue_deduction(self.employee, [(SHIRT, 300)], nowdate(), add_years(nowdate(), -5))
		self.assertEqual((result.applicable, flt(result.amount), result.days_since_last_issue), (1, 300, 100))

	def test_form_estimate_before_save(self):
		"""The form shows the automatic deduction as soon as Employee, Item and Qty are filled."""
		self.past_issue(add_days(nowdate(), -100))
		estimate = get_deduction_estimate(self.employee, SHIRT, 2)
		self.assertEqual(estimate["salary_deduction_applicable"], 1)
		self.assertEqual(estimate["days_since_last_issue"], 100)
		self.assertEqual(flt(estimate["estimated_deduction"]), 2 * RATE)
		# no item yet: Yes / No already known from the employee's last uniform issue, amount follows the item
		no_item = get_deduction_estimate(self.employee, None, 1)
		self.assertEqual((no_item["salary_deduction_applicable"], flt(no_item["estimated_deduction"])), (1, 0))

	def test_last_issue_of_any_item_counts(self):
		make_item("_TEST-REISSUE-CAP", GROUP, valuation_rate=50)
		self.past_issue(add_days(nowdate(), -20))  # a shirt
		result = reissue_deduction(self.employee, [("_TEST-REISSUE-CAP", 50)], nowdate(), add_years(nowdate(), -5))
		self.assertEqual((result.applicable, flt(result.amount), result.days_since_last_issue), (1, 50, 20))

	def test_hr_sets_deduction_by_hand_and_it_reaches_the_issue(self):
		self.past_issue(add_days(nowdate(), -30))  # automatic: deducted
		# changed without a reason: refused
		with self.assertRaises(UniformReissueError) as ctx:
			self.request(salary_deduction_applicable=0, deduction_set_manually=1)
		self.assertIn("Deduction Change Reason", str(ctx.exception))
		doc = self.request(salary_deduction_applicable=0, deduction_set_manually=1,
			deduction_change_reason="Damaged in a workplace accident")
		self.assertEqual((doc.salary_deduction_applicable, flt(doc.estimated_deduction)), (0, 0))
		self.assertIn("Changed by HR", doc.deduction_basis)
		self.assertIn("workplace accident", doc.deduction_basis)
		doc.send_for_approval()
		doc.approve()
		issue = make_uniform_issue(doc.name)
		self.assertEqual((issue.deduction_set_manually, issue.salary_deduction_applicable), (1, 0))
		self.assertEqual(issue.deduction_change_reason, "Damaged in a workplace accident")
		issue.insert()
		self.assertEqual((issue.salary_deduction_applicable, flt(issue.deduction_amount)), (0, 0))
		issue.submit()
		self.assertFalse(issue.additional_salary)
		# and the other way: HR switches it on where the rule says no
		self.settings(days=0)
		direct = self.direct(salary_deduction_applicable=1, deduction_set_manually=1,
			deduction_change_reason="Lost through negligence").insert()
		self.assertEqual(direct.salary_deduction_applicable, 1)
		self.assertEqual(flt(direct.deduction_amount), flt(direct.total_amount))

	def test_no_deduction_beyond_days(self):
		self.past_issue(add_days(nowdate(), -400))
		result = reissue_deduction(self.employee, [(SHIRT, 300)], nowdate(), add_years(nowdate(), -5))
		self.assertEqual((result.applicable, flt(result.amount)), (0, 0))
		self.assertEqual(result.days_since_last_issue, 400)

	def test_exactly_at_days_is_not_deducted(self):
		self.past_issue(add_days(nowdate(), -365))
		self.assertEqual(reissue_deduction(self.employee, [(SHIRT, 300)], nowdate(), add_years(nowdate(), -5)).applicable, 0)

	def test_service_below_minimum_has_its_own_rule(self):
		self.settings(rule=FIXED, fixed=150)
		self.past_issue(add_days(nowdate(), -400))  # beyond the days, still deducted
		result = reissue_deduction(self.employee, [(SHIRT, 300)], nowdate(), add_months(nowdate(), -6))
		self.assertEqual((result.applicable, flt(result.amount)), (1, 150))
		self.settings(months=0)  # rule off: back to the days rule
		self.assertEqual(reissue_deduction(self.employee, [(SHIRT, 300)], nowdate(), add_months(nowdate(), -6)).applicable, 0)

	# --- flow 1: employee request -----------------------------------------------------------------
	def test_request_flow_to_issue(self):
		self.past_issue(add_days(nowdate(), -500))
		doc = self.request(size="L")
		self.assertEqual(doc.status, DRAFT)
		self.assertEqual(doc.request_date.__str__(), nowdate())
		self.assertEqual(doc.salary_deduction_applicable, 0)
		self.assertTrue(doc.last_issue_date)
		with self.assertRaises(UniformReissueError):
			make_uniform_issue(doc.name)  # not approved yet
		doc.send_for_approval()
		self.assertEqual(doc.status, PENDING)
		doc.approve()
		self.assertEqual(doc.status, APPROVED)

		issue = make_uniform_issue(doc.name)
		self.assertEqual((issue.source, issue.uniform_reissue_request, issue.reissue_reason), (FROM_REQUEST, doc.name, "Torn"))
		self.assertEqual([(r.item_code, r.size, flt(r.qty)) for r in issue.items], [(SHIRT, "L", 1)])
		issue.insert()
		issue.submit()
		self.assertTrue(frappe.db.get_value("Stock Ledger Entry", {"voucher_no": issue.stock_entry, "item_code": SHIRT}))
		self.assertFalse(issue.salary_deduction_applicable)
		doc.reload()
		self.assertEqual((doc.status, doc.employee_uniform_issue), (ISSUED, issue.name))

		# issued once only; the Employee list's yearly cycle ignores the reissue
		with self.assertRaises(UniformReissueError):
			make_uniform_issue(doc.name)
		self.assertNotEqual(frappe.db.get_value("Employee", self.employee, "alt_uniform_issue"), issue.name)

		issue.cancel()
		doc.reload()
		self.assertEqual((doc.status, doc.employee_uniform_issue), (APPROVED, None))

	def test_reject(self):
		doc = self.request()
		doc.send_for_approval()
		with self.assertRaises(UniformReissueError):
			doc.reject("")
		doc.reject("Uniform is in good condition.")
		self.assertEqual(doc.status, REJECTED)
		with self.assertRaises(UniformReissueError):
			make_uniform_issue(doc.name)
		with self.assertRaises(UniformReissueError):
			doc.approve()  # only Pending is decided

	def test_issue_needs_approved_request_and_its_item(self):
		doc = self.request()
		issue = self.direct(source=FROM_REQUEST, uniform_reissue_request=doc.name)
		with self.assertRaises(frappe.ValidationError) as ctx:
			issue.insert()
		self.assertIn("Only an Approved request can be issued", str(ctx.exception))
		doc.send_for_approval()
		doc.approve()
		make_item("_TEST-REISSUE-CAP", GROUP, valuation_rate=50)
		issue = self.direct(source=FROM_REQUEST, uniform_reissue_request=doc.name,
			items=[{"item_code": SHIRT, "qty": 1}, {"item_code": "_TEST-REISSUE-CAP", "qty": 1}])
		with patch(STOCK_BALANCE, return_value=100), self.assertRaises(frappe.ValidationError) as ctx:
			issue.insert()
		self.assertIn("is for item", str(ctx.exception))

	def test_stock_not_available(self):
		doc = self.approved()
		with patch(REQUEST_STOCK, return_value=0), self.assertRaises(frappe.ValidationError) as ctx:
			make_uniform_issue(doc.name)
		self.assertIn("Stock not available", str(ctx.exception))
		issue = make_uniform_issue(doc.name)
		with patch(STOCK_BALANCE, return_value=0), self.assertRaises(frappe.ValidationError) as ctx:
			issue.insert()
		self.assertIn("Stock not available", str(ctx.exception))

	# --- flow 2: HR direct issue --------------------------------------------------------------------
	def test_direct_issue_needs_reason(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.direct(reissue_reason=None).insert()
		self.assertIn("Reason is mandatory", str(ctx.exception))
		doc = self.direct().insert()
		self.assertEqual((doc.source, doc.uniform_reissue_request), (DIRECT, None))
		# a regular (yearly) issue needs no reason
		regular = self.direct(source=REGULAR, reissue_reason=None, reason_detail=None).insert()
		self.assertEqual(regular.salary_deduction_applicable, 0)

	def test_deducted_direct_issue_makes_additional_salary(self):
		self.past_issue(add_days(nowdate(), -30))
		doc = self.direct().insert()
		self.assertEqual((doc.salary_deduction_applicable, flt(doc.deduction_amount)), (1, flt(doc.total_amount)))
		self.assertTrue(doc.deduction_amount > 0)
		self.assertEqual(doc.days_since_last_issue, 30)
		doc.submit()
		salary = frappe.get_doc("Additional Salary", doc.additional_salary)
		self.assertEqual((salary.docstatus, salary.salary_component, flt(salary.amount)), (1, COMPONENT, flt(doc.deduction_amount)))
		self.assertEqual((salary.ref_doctype, salary.ref_docname), (ISSUE, doc.name))
		doc.cancel()
		self.assertEqual(frappe.db.get_value("Additional Salary", salary.name, "docstatus"), 2)

	# --- access ---------------------------------------------------------------------------------
	def test_employee_sees_and_edits_only_own(self):
		user = "_test_reissue_employee@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "Reissue", "send_welcome_email": 0}
				).insert(ignore_permissions=True)
		# the site's User hooks manage roles: the plain self-service role is written directly
		if "Employee" not in frappe.get_roles(user):
			frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles",
				"role": "Employee"}).db_insert()
			frappe.clear_cache(user=user)
		frappe.db.set_value("Employee", self.employee, "user_id", user)
		mine = self.request()
		conditions = get_permission_query_conditions(user)
		self.assertIn(frappe.db.escape(self.employee), conditions)
		if self.other:
			self.assertNotIn(frappe.db.escape(self.other), conditions)
			theirs = frappe.get_doc({"doctype": DOCTYPE, "employee": self.other, "uniform_item": SHIRT, "qty": 1,
				"reason": "Lost", "reason_detail": "Lost on site."})
			self.assertFalse(frappe.has_permission(DOCTYPE, "read", theirs, user=user))
		self.assertTrue(frappe.has_permission(DOCTYPE, "write", mine, user=user))

		frappe.set_user(user)
		mine = frappe.get_doc(DOCTYPE, mine.name)
		mine.send_for_approval()
		with self.assertRaises(frappe.PermissionError):
			mine.approve()
		mine.reload()
		mine.reason_detail = "changed after sending"
		with self.assertRaises(UniformReissueError):
			mine.save()

	def test_employee_requests_from_profile(self):
		"""Request Uniform on the profile: own employee from the session, sent to HR, only own requests listed."""
		user = "_test_reissue_employee3@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "Reissue3", "send_welcome_email": 0}
				).insert(ignore_permissions=True)
		if "Employee" not in frappe.get_roles(user):
			frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles",
				"role": "Employee"}).db_insert()
			frappe.clear_cache(user=user)
		values = {"uniform_item": SHIRT, "qty": 2, "size": "L", "reason": "Torn", "reason_detail": "Sleeve torn."}

		frappe.set_user(user)
		with self.assertRaises(UniformReissueError):  # no employee linked to the user
			request_uniform(**values)

		frappe.set_user("Administrator")
		frappe.db.set_value("Employee", self.employee, "user_id", user)
		frappe.set_user(user)
		doc = frappe.get_doc(DOCTYPE, request_uniform(**values))
		self.assertEqual((doc.employee, doc.status, doc.size, flt(doc.qty), doc.owner),
			(self.employee, PENDING, "L", 2, user))
		self.assertIn(doc.name, [r.name for r in get_employee_requests(self.employee)])
		with self.assertRaises(UniformReissueError):
			request_uniform(**{**values, "reason": None})
		with self.assertRaises(frappe.PermissionError):
			doc.approve()
		with self.assertRaises(frappe.PermissionError):
			make_uniform_issue(doc.name)

		# a decided request is not sent again, even when the form claims it is a Draft
		doc.reload()
		doc.status = DRAFT
		with self.assertRaises(UniformReissueError):
			doc.send_for_approval()

		frappe.set_user("Administrator")
		doc.reload()
		doc.approve()
		self.assertEqual(doc.status, APPROVED)

	def test_back_to_automatic_clears_the_override(self):
		self.past_issue(add_days(nowdate(), -30))  # automatic: deducted
		# HR "changes" it to what the rule says anyway: no override, no reason needed or kept
		doc = self.request(salary_deduction_applicable=1, deduction_set_manually=1, deduction_change_reason="x")
		self.assertEqual((doc.salary_deduction_applicable, doc.deduction_set_manually, doc.deduction_change_reason),
			(1, 0, None))

	def test_employee_cannot_set_deduction_by_hand(self):
		user = "_test_reissue_employee2@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "Reissue2", "send_welcome_email": 0}
				).insert(ignore_permissions=True)
		if "Employee" not in frappe.get_roles(user):
			frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles",
				"role": "Employee"}).db_insert()
			frappe.clear_cache(user=user)
		frappe.db.set_value("Employee", self.employee, "user_id", user)
		self.past_issue(add_days(nowdate(), -30))  # automatic: deducted
		frappe.set_user(user)
		doc = self.request(salary_deduction_applicable=0, deduction_set_manually=1)
		self.assertEqual((doc.salary_deduction_applicable, doc.deduction_set_manually), (1, 0))

		# the Last Issue and Deduction section is HR's only: hidden from the employee (permlevel 1)
		for field in ("salary_deduction_applicable", "estimated_deduction", "last_issue_date", "deduction_basis"):
			self.assertFalse(doc.has_permlevel_access_to(field, permission_type="read"), field)
		self.assertTrue(doc.has_permlevel_access_to("reason", permission_type="read"))
		self.assertEqual(get_deduction_estimate(self.employee, SHIRT, 1), {})
		frappe.set_user("Administrator")
		self.assertTrue(doc.has_permlevel_access_to("salary_deduction_applicable", permission_type="read"))
