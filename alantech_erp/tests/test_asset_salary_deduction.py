# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Asset damage and missing: salary deduction (ClickUp 14yr2e58x82).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_asset_salary_deduction

Unit: the doctype (submittable, HR Manager submits, HR User prepares drafts) and the handover row fields.
Integration, with a free single asset of the site and an active employee of its company with a Salary
Structure Assignment (skipped when there is none): a Damaged return creates and submits the deduction
and its Additional Salary ("Asset Recovery" Deduction); Recover From Salary unticked creates none; a
Missing deduction notifies HR Managers and leaves the Custodian; the wrong custodian is refused;
cancelling the deduction / the Receipt cancels the Additional Salary; a submitted Salary Slip that
deducted it blocks the cancel; the salary slip shows the deduction.
Left / relieved employees (ClickUp 14yr2e595dm): no Issue once the Relieving Date has come (status
still Active); a damaged return is dated on the Relieving Date; when payroll cannot take the deduction
the return and its Asset Repair still go through, without the deduction.
ClickUp 14yr2e595ga: no Issue until payroll (payroll fields + Salary Structure Assignment) is completed;
a damaged return of a Left employee relieved a year ago, whose final slip is processed, is still
deducted (next unprocessed payroll date, after the Relieving Date); a Missing deduction of a Left
employee dated after the Relieving Date is accepted.
Data: each test runs in a savepoint that is rolled back.
"""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_to_date, flt, get_first_day, get_last_day, now_datetime, nowdate

from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import (
	COMPONENT,
	AssetSalaryDeductionError,
	asset_value,
)

DOCTYPE = "Asset Salary Deduction"
HANDOVER = "Employee Asset Handover"


class UnitTestAssetSalaryDeduction(UnitTestCase):
	def test_doctype(self):
		meta = frappe.get_meta(DOCTYPE)
		self.assertTrue(meta.is_submittable)
		self.assertEqual(meta.get_field("reason").options.split("\n"), ["Missing", "Damaged"])
		perms = {p.role: p for p in meta.permissions}
		self.assertTrue(perms["HR Manager"].submit and perms["HR Manager"].cancel)
		self.assertTrue(perms["HR User"].create and perms["HR User"].write)
		self.assertFalse(perms["HR User"].submit or perms["HR User"].cancel)

	def test_handover_row_fields(self):
		meta = frappe.get_meta(f"{HANDOVER} Item")
		recover = meta.get_field("recover_from_salary")
		self.assertEqual((recover.fieldtype, recover.default), ("Check", "1"))
		self.assertIn("Damaged", recover.depends_on)
		self.assertIn("Receipt", recover.depends_on)
		self.assertEqual(meta.get_field("deduction_amount").fieldtype, "Currency")
		self.assertTrue(meta.get_field("asset_salary_deduction").read_only)


class IntegrationTestAssetSalaryDeduction(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		assets = frappe.get_all("Asset", filters={"docstatus": 1, "custodian": ["is", "not set"], "asset_quantity": ["<=", 1],
			"status": ["not in", ("Sold", "Scrapped", "Out of Order")]}, fields=["name", "company", "location"])
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import unrepaired
		assets = [a for a in assets if a.name not in unrepaired([a.name for a in assets]) and asset_value(a.name) > 0]
		if not assets:
			raise cls.skipTest(cls, "Need a free submitted single asset with a value")
		cls.asset = assets[0]
		with_salary = frappe.get_all("Salary Structure Assignment",
			filters={"docstatus": 1, "company": cls.asset.company, "from_date": ["<=", get_first_day(nowdate())]},
			pluck="employee")
		employees = frappe.get_all("Employee", filters={"status": "Active", "company": cls.asset.company,
			"name": ["in", with_salary or [""]], "relieving_date": ["is", "not set"]}, pluck="name", order_by="creation")
		employees = [e for e in employees if not frappe.db.exists("Salary Slip", {"employee": e, "docstatus": 1,
			"end_date": [">=", nowdate()]})]
		if len(employees) < 2:
			raise cls.skipTest(cls, "Need two active employees with a Salary Structure Assignment and no slip this month")
		cls.employee, cls.other = employees[:2]

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("asset_deduction")
		self.addCleanup(frappe.db.rollback, save_point="asset_deduction")
		self.when = now_datetime()

	def handover(self, transaction_type, employee=None, **row):
		self.when = add_to_date(self.when, minutes=1)
		item = {"asset": self.asset.name, "qty": 1, **row}
		if transaction_type == "Receipt":
			item["return_location"] = self.asset.location
		doc = frappe.get_doc({"doctype": HANDOVER, "transaction_type": transaction_type, "transaction_date": self.when,
			"employee": employee or self.employee, "items": [item]}).insert()
		doc.submit()
		return doc

	def missing(self, employee=None, **values):
		return frappe.get_doc({"doctype": DOCTYPE, "reason": "Missing", "employee": employee or self.employee,
			"asset": self.asset.name, "payroll_date": nowdate(), **values}).insert()

	def additional_salary(self, deduction):
		return frappe.get_doc("Additional Salary", frappe.db.get_value(DOCTYPE, deduction, "additional_salary"))

	# --- damaged return ---------------------------------------------------
	def test_damaged_return_creates_submitted_deduction(self):
		self.handover("Issue")
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Screen cracked")
		row = receipt.items[0]
		self.assertTrue(row.recover_from_salary)
		self.assertEqual(flt(row.deduction_amount), asset_value(self.asset.name))  # prefilled with current value
		self.assertTrue(row.asset_repair and row.asset_salary_deduction)
		deduction = frappe.get_doc(DOCTYPE, row.asset_salary_deduction)
		self.assertEqual((deduction.docstatus, deduction.reason, deduction.employee_asset_handover, deduction.asset_repair),
			(1, "Damaged", receipt.name, row.asset_repair))
		salary = self.additional_salary(deduction.name)
		self.assertEqual((salary.docstatus, salary.salary_component, flt(salary.amount), salary.ref_docname),
			(1, COMPONENT, flt(row.deduction_amount), deduction.name))
		self.assertEqual(frappe.db.get_value("Salary Component", COMPONENT, "type"), "Deduction")

	def test_edited_amount_and_untick(self):
		self.handover("Issue")
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Dent", deduction_amount=750)
		self.assertEqual(flt(self.additional_salary(receipt.items[0].asset_salary_deduction).amount), 750)

	def test_untick_creates_no_deduction(self):
		self.handover("Issue")
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Normal wear", recover_from_salary=0)
		self.assertFalse(receipt.items[0].asset_salary_deduction)
		self.assertEqual(flt(receipt.items[0].deduction_amount), 0)

	def test_good_row_never_recovers(self):
		self.handover("Issue")
		receipt = self.handover("Receipt", condition="Good", recover_from_salary=1, deduction_amount=10)
		self.assertEqual((receipt.items[0].recover_from_salary, flt(receipt.items[0].deduction_amount)), (0, 0))

	def test_cancel_receipt_cancels_deduction(self):
		self.handover("Issue")
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Broken hinge")
		name = receipt.items[0].asset_salary_deduction
		salary = frappe.db.get_value(DOCTYPE, name, "additional_salary")
		receipt.reload()
		receipt.cancel()
		self.assertEqual(frappe.db.get_value(DOCTYPE, name, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Additional Salary", salary, "docstatus"), 2)

	# --- missing asset ----------------------------------------------------
	def test_missing_notifies_hr_managers_and_keeps_custodian(self):
		self.handover("Issue")
		doc = self.missing()
		self.assertEqual(flt(doc.deduction_amount), asset_value(self.asset.name))
		doc.deduction_amount = 1234
		doc.save()
		doc.submit()
		self.assertEqual(flt(self.additional_salary(doc.name).amount), 1234)
		self.assertEqual(frappe.db.get_value("Asset", self.asset.name, "custodian"), self.employee)
		from alantech_erp.alantech.doctype.document.document import get_hr_managers
		if [u for u in get_hr_managers() if u not in ("Administrator", "Guest")]:
			self.assertTrue(frappe.db.exists("Notification Log", {"document_type": DOCTYPE, "document_name": doc.name}))

	def test_wrong_custodian_refused(self):
		self.handover("Issue", employee=self.other)
		with self.assertRaisesRegex(AssetSalaryDeductionError, "not the custodian"):
			self.missing()

	def test_asset_not_issued_refused(self):
		with self.assertRaisesRegex(AssetSalaryDeductionError, "not the custodian"):
			self.missing()

	def test_duplicate_missing_refused(self):
		self.handover("Issue")
		self.missing()
		with self.assertRaises(AssetSalaryDeductionError):
			self.missing()

	def test_cancel_deduction_cancels_additional_salary(self):
		self.handover("Issue")
		doc = self.missing()
		doc.submit()
		salary = doc.additional_salary or frappe.db.get_value(DOCTYPE, doc.name, "additional_salary")
		doc.reload()
		doc.cancel()
		self.assertEqual(frappe.db.get_value("Additional Salary", salary, "docstatus"), 2)

	# --- payroll ----------------------------------------------------------
	def salary_slip(self):
		slip = frappe.get_doc({"doctype": "Salary Slip", "employee": self.employee, "posting_date": get_last_day(nowdate()),
			"start_date": get_first_day(nowdate()), "end_date": get_last_day(nowdate()), "payroll_frequency": "Monthly"})
		slip.insert()
		return slip

	def test_salary_slip_deducts_and_blocks_cancel(self):
		self.handover("Issue")
		doc = self.missing(deduction_amount=500)
		doc.submit()
		doc.reload()
		try:
			slip = self.salary_slip()
		except Exception as e:  # the site's payroll setup may not allow a slip for this employee
			self.skipTest(f"Salary Slip could not be made: {e}")
		rows = [d for d in slip.deductions if d.additional_salary == doc.additional_salary]
		self.assertEqual((len(rows), rows[0].salary_component, flt(rows[0].amount)), (1, COMPONENT, 500))
		try:
			slip.submit()
		except frappe.ValidationError:
			# e.g. "Net Pay cannot be less than 0" with no payment days on the site: mark it processed
			# directly (rolled back), which is all the cancel rule looks at
			frappe.db.set_value("Salary Slip", slip.name, "docstatus", 1)
			frappe.db.set_value("Salary Detail", {"parent": slip.name}, "docstatus", 1)
		with self.assertRaisesRegex(AssetSalaryDeductionError, "already deducted"):
			doc.cancel()

	# --- left / relieved employee (ClickUp 14yr2e595dm) -------------------
	def relieve(self, employee, days=-1):
		from frappe.utils import add_days

		frappe.db.set_value("Employee", employee, "relieving_date", add_days(nowdate(), days))  # status stays Active

	def test_issue_refused_to_relieved_employee(self):
		self.relieve(self.employee)
		with self.assertRaisesRegex(frappe.ValidationError, "Cannot assign asset to a Left / Relieved employee"):
			self.handover("Issue")

	def test_issue_allowed_while_serving_notice(self):
		self.relieve(self.employee, days=20)  # Relieving Date still ahead
		self.assertEqual(self.handover("Issue").docstatus, 1)

	def test_issue_refused_to_left_employee(self):
		frappe.db.set_value("Employee", self.employee, "status", "Left")
		with self.assertRaisesRegex(frappe.ValidationError, "Cannot assign asset to a Left employee"):
			self.handover("Issue")

	def test_relieved_damaged_return_deducted_on_relieving_date(self):
		from frappe.utils import getdate

		self.handover("Issue")
		self.relieve(self.employee)
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Screen cracked")
		row = receipt.items[0]
		self.assertTrue(row.asset_repair and row.asset_salary_deduction)
		payroll_date = frappe.db.get_value(DOCTYPE, row.asset_salary_deduction, "payroll_date")
		relieving = frappe.db.get_value("Employee", self.employee, "relieving_date")
		self.assertLessEqual(getdate(payroll_date), getdate(relieving))

	def test_return_not_blocked_when_payroll_cannot_deduct(self):
		from unittest.mock import patch

		from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import AssetSalaryDeduction

		self.handover("Issue")
		self.relieve(self.employee)

		def refuse(doc):
			frappe.throw("Payroll for the Relieving Date is already done.")

		with patch.object(AssetSalaryDeduction, "validate_payroll_date", refuse):
			receipt = self.handover("Receipt", condition="Damaged", issue_description="Screen cracked")
		row = receipt.items[0]
		self.assertEqual(receipt.docstatus, 1)  # received
		self.assertTrue(row.asset_repair)  # sent to repair
		self.assertFalse(row.asset_salary_deduction)  # only the deduction is left out
		self.assertFalse(frappe.db.exists(DOCTYPE, {"employee_asset_handover": receipt.name}))
		self.assertFalse(frappe.db.get_value("Asset", self.asset.name, "custodian"))


	# --- payroll completed / Left employees (ClickUp 14yr2e595ga) ----------
	def check_issue_payroll(self):
		frappe.flags.alt_check_issue_payroll = True
		self.addCleanup(setattr, frappe.flags, "alt_check_issue_payroll", None)

	def test_issue_refused_without_salary_structure(self):
		from alantech_erp.setup.issue_payroll_check import PayrollNotCompletedError

		self.check_issue_payroll()
		frappe.db.set_value("Salary Structure Assignment", {"employee": self.employee, "docstatus": 1}, "docstatus", 2)
		with self.assertRaisesRegex(PayrollNotCompletedError, "Cannot issue - Payroll / Salary Structure not completed"):
			self.handover("Issue")

	def test_issue_refused_with_payroll_fields_missing(self):
		from unittest.mock import patch

		from alantech_erp.setup.issue_payroll_check import PayrollNotCompletedError

		self.check_issue_payroll()
		with patch("alantech_erp.setup.issue_payroll_check.missing_payroll_fields", return_value=["Salary Mode"]):
			with self.assertRaisesRegex(PayrollNotCompletedError, "Salary Mode"):
				self.handover("Issue")

	def test_issue_allowed_with_payroll_completed(self):
		from unittest.mock import patch

		self.check_issue_payroll()
		with patch("alantech_erp.setup.issue_payroll_check.missing_payroll_fields", return_value=[]):
			self.assertEqual(self.handover("Issue").docstatus, 1)

	def leave_a_year_ago(self):
		"""Left, relieved a year ago; the final salary slip (covering the Relieving Date) is processed."""
		from unittest.mock import patch

		from frappe.utils import add_years, getdate

		relieving = getdate(add_years(nowdate(), -1))
		frappe.db.set_value("Employee", self.employee, {"status": "Left", "relieving_date": relieving})
		patcher = patch("alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case.paid_slip",
		                side_effect=lambda employee, date: "SAL-FINAL" if getdate(date) == relieving else None)
		patcher.start()
		self.addCleanup(patcher.stop)
		return relieving

	def test_left_employee_damaged_return_still_deducted(self):
		from frappe.utils import getdate

		self.handover("Issue")
		relieving = self.leave_a_year_ago()
		receipt = self.handover("Receipt", condition="Damaged", issue_description="Screen cracked")
		row = receipt.items[0]
		self.assertTrue(row.asset_salary_deduction)
		deduction = frappe.get_doc(DOCTYPE, row.asset_salary_deduction)
		self.assertEqual(deduction.docstatus, 1)
		self.assertGreater(getdate(deduction.payroll_date), relieving)
		salary = self.additional_salary(deduction.name)
		self.assertEqual((salary.docstatus, salary.salary_component), (1, COMPONENT))
		self.assertEqual(getdate(salary.payroll_date), getdate(deduction.payroll_date))

	def test_left_employee_missing_deduction_after_relieving_date(self):
		self.handover("Issue")
		self.leave_a_year_ago()
		doc = self.missing()
		doc.submit()
		self.assertEqual(self.additional_salary(doc.name).docstatus, 1)

	def test_default_payroll_date_after_processed_final_slip(self):
		from frappe.utils import getdate

		from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import deduction_payroll_date

		relieving = self.leave_a_year_ago()
		self.assertEqual(deduction_payroll_date(self.employee), getdate(nowdate()))
		self.assertGreater(deduction_payroll_date(self.employee), relieving)

	def test_default_payroll_date_is_unprocessed_final_slip(self):
		from frappe.utils import add_days, getdate

		from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import deduction_payroll_date

		self.relieve(self.employee, days=-3)  # final slip not processed yet
		self.assertEqual(deduction_payroll_date(self.employee), getdate(add_days(nowdate(), -3)))

	def test_default_payroll_date_relieved_long_ago_without_slip(self):
		"""No final slip in the system for an old Relieving Date: never dated back a year."""
		from frappe.utils import add_years, getdate

		from alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction import deduction_payroll_date

		frappe.db.set_value("Employee", self.employee, {"status": "Left", "relieving_date": add_years(nowdate(), -1)})
		self.assertEqual(deduction_payroll_date(self.employee), getdate(nowdate()))
