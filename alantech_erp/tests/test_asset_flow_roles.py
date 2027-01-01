# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The employee asset flow for each role: part of a grouped asset damaged, the amount HR recovers, the repair HR
completes, own requests, rights and what the employee is told. Own data, rolled back."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty, held_qty
from alantech_erp.setup.asset_request_return import HANDOVER, get_handover
from alantech_erp.tests.test_employee_asset_history import raw

P = "_T-AFR"
EMPLOYEE, HR_EMPLOYEE, CATEGORY = f"{P}-EMP", f"{P}-HR", f"{P} Phone"
USER, HR = "afr-emp@example.com", "afr-hr@example.com"
NOTIFY = "frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification"


class TestAssetFlowRoles(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("asset_flow")
		self.addCleanup(frappe.db.rollback, save_point="asset_flow")
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_value("Company", {})
		raw("Asset Category", CATEGORY, asset_category_name=CATEGORY)
		raw("Location", f"{P} Store", location_name=f"{P} Store")
		for name, user, roles in ((EMPLOYEE, USER, ["Employee"]), (HR_EMPLOYEE, HR, ["Employee", "HR Manager", "HR User"])):
			raw("Employee", name, employee=name, employee_name=name, first_name=name, company=self.company,
				status="Active", date_of_joining="2020-01-01", user_id=user)
			frappe.get_doc({"doctype": "User", "email": user, "first_name": name, "send_welcome_email": 0,
				"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
		self.asset = raw("Asset", f"{P}-GROUP", asset_name="Phone", company=self.company, docstatus=1, status="Submitted",
			asset_quantity=5, asset_category=CATEGORY, location=f"{P} Store", value_after_depreciation=50000,
			net_purchase_amount=50000, purchase_date="2026-01-01").name

	def give(self, qty):
		doc = frappe.get_doc({"doctype": HANDOVER, "transaction_type": "Issue", "transaction_date": now_datetime(),
			"employee": EMPLOYEE, "company": self.company, "items": [{"asset": self.asset, "qty": qty}]})
		doc.insert().submit()
		return doc

	def request_return(self):
		return frappe.get_doc({"doctype": "Asset Request", "request_type": "Return", "employee": EMPLOYEE,
			"company": self.company, "asset": self.asset}).insert()

	def approve(self, request, **values):
		request.update({"status": "Approved", **values})
		request.submit()
		return frappe.get_doc(HANDOVER, get_handover(request.name))

	def test_one_of_three_is_damaged(self):
		self.give(3)
		request = self.request_return()
		self.assertEqual((request.alt_held_qty, request.alt_return_qty), (3, 3))
		handover = self.approve(request, alt_condition="Damaged", alt_damage_details="Screen", alt_return_qty=1, alt_deduction_amount=2500)
		row = handover.items[0]
		self.assertEqual((row.qty, row.recover_from_salary, row.deduction_amount), (1, 1, 2500))
		self.assertEqual(held_qty(self.asset), {EMPLOYEE: 2})
		self.assertEqual(available_qty(self.asset), 2)  # the two good ones in the store; the damaged one is not counted
		self.give(1)
		self.assertRaises(frappe.ValidationError, self.give, 2)
		# undone although a unit is under repair
		handover.reload()
		handover.cancel()
		frappe.get_doc("Asset Request", request.name).cancel()
		self.assertFalse(frappe.db.exists("Asset Repair", {"asset": self.asset}))

	def test_quantity_held_is_the_limit(self):
		self.give(2)
		request = self.request_return()
		self.assertRaises(frappe.ValidationError, self.approve, request, alt_condition="Good", alt_return_qty=3)

	def test_amount_is_shown_before_approving(self):
		self.give(2)
		request = self.request_return()
		request.update({"alt_condition": "Damaged", "alt_damage_details": "Screen", "alt_return_qty": 1})
		request.save()
		self.assertEqual(request.alt_deduction_amount, 10000)
		request.alt_recover_from_salary = 0
		request.save()
		self.assertEqual(request.alt_deduction_amount, 0)
		row = self.approve(request).items[0]
		self.assertEqual((row.recover_from_salary, row.deduction_amount), (0, 0))

	def test_hr_completes_the_repair(self):
		self.give(1)
		self.approve(self.request_return(), alt_condition="Damaged", alt_damage_details="Screen", alt_recover_from_salary=0)
		repair = frappe.get_doc("Asset Repair", {"asset": self.asset})
		self.assertEqual(available_qty(self.asset), 4)
		frappe.set_user(HR)
		repair.update({"repair_status": "Completed", "completion_date": now_datetime()})
		repair.submit()
		frappe.set_user("Administrator")
		self.assertEqual(available_qty(self.asset), 5)

	def test_own_request(self):
		request = frappe.get_doc({"doctype": "Asset Request", "request_type": "Issue", "employee": HR_EMPLOYEE,
			"company": self.company, "asset_category": CATEGORY}).insert()
		frappe.set_user(HR)
		request = frappe.get_doc("Asset Request", request.name)
		request.status = "Approved"
		self.assertRaises(frappe.PermissionError, request.submit)

	def test_rights(self):
		for role, doctype, rights in (
			("HR Manager", "Asset Repair", ("read", "write", "submit", "cancel")),
			("HR Manager", "Asset Movement", ("create", "submit", "cancel")),
			("HR User", "Asset Movement", ("create", "submit")),
		):
			perm = next(p for p in frappe.get_meta(doctype).permissions if p.role == role and not p.permlevel)
			self.assertTrue(all(perm.get(r) for r in rights), (role, doctype))

	def test_employee_is_told(self):
		with patch(NOTIFY) as notify:
			self.give(1)
			request = self.request_return()
			notify.reset_mock()
			self.approve(request, alt_condition="Good")
			rejected = frappe.get_doc({"doctype": "Asset Request", "request_type": "Issue", "employee": EMPLOYEE,
				"company": self.company, "asset_category": CATEGORY}).insert()
			rejected.update({"status": "Rejected", "rejection_reason": "No budget"})
			rejected.submit()
		told = [c.args[1]["subject"] for c in notify.call_args_list if c.args[0] == [USER]]
		self.assertEqual(len(told), 2, told)
		self.assertIn("accepted", told[0])
		self.assertIn("rejected", told[1])
