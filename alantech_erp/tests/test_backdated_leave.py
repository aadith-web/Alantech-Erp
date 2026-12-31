# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.setup import backdated_leave as bl

USERS = {"bl-emp@example.com": "Employee", "bl-hr@example.com": "HR Manager"}
EMP, HR = USERS
PAST = add_days(nowdate(), -3)


class TestBackdatedLeave(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")
		for user, role in USERS.items():
			frappe.get_doc({"doctype": "User", "email": user, "first_name": user, "send_welcome_email": 0, "roles": [{"role": role}]}).insert(ignore_permissions=True)
			doc = frappe.get_doc({"doctype": "Employee", "employee_name": user, "first_name": user, "status": "Active", "user_id": user, "date_of_joining": "2020-01-01"})
			doc.name = f"_T-{user}"
			doc.db_insert()
		self.set(1, "HR Manager", 0)

	def set(self, restrict, role, own):
		for field, value in ((bl.RESTRICT, restrict), (bl.ROLE, role), (bl.OWN, own)):
			frappe.db.set_single_value(bl.SETTINGS, field, value)

	def refused(self, user, employee, date=PAST):
		frappe.set_user(user)
		return bool(bl.refusal(f"_T-{employee}", date))

	def test_who_may(self):
		self.assertTrue(self.refused(EMP, EMP))
		self.assertFalse(self.refused(EMP, EMP, nowdate()))
		self.assertFalse(self.refused(HR, EMP))
		self.assertTrue(self.refused(HR, HR))
		self.set(1, "HR Manager", 1)
		self.assertFalse(self.refused(HR, HR))
		self.set(0, "HR Manager", 0)
		self.assertFalse(self.refused(EMP, EMP))

	def test_approval_after_the_leave_began(self):
		def leave(**values):
			return frappe.get_doc({"doctype": "Leave Application", "employee": f"_T-{EMP}", "leave_type": "Casual Leave", "from_date": PAST, "to_date": PAST, **values})

		frappe.set_user(EMP)
		doc = leave()
		with patch.object(type(doc), "validate_other_dates") as rest:
			self.assertRaises(frappe.ValidationError, doc.validate_dates)  # new
			doc.name = "_T-LA"
			doc.set("__islocal", 0)
			with patch.object(type(doc), "is_new", return_value=False):
				doc._doc_before_save = leave()
				doc.validate_dates()  # only approved, the dates are as they were
				rest.assert_called_once()
				doc._doc_before_save = leave(from_date=nowdate(), to_date=nowdate())
				self.assertRaises(frappe.ValidationError, doc.validate_dates)  # moved to the past
