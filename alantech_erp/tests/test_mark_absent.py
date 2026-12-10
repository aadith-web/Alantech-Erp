# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Absent for a working day without check-in (alantech/doctype/session_log/absent.py).

TEST-PABS-* employees made once per class (the class transaction is rolled back); each test runs in
its own savepoint.
"""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_datetime, getdate, today

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.alantech.doctype.session_log import absent
from alantech_erp.alantech.doctype.session_log.calculation import get_day_type, get_shift, get_shift_window
from alantech_erp.setup.shifts import DEFAULT_SHIFT
from alantech_erp.tests.test_phase0_employee_user import employee_doc


def make_employee(number, **extra):
	extra.setdefault("default_shift", DEFAULT_SHIFT)
	emp = employee_doc(f"Abs {number}", f"TEST-PABS-{number}", None, **extra)
	emp.insert(ignore_permissions=True)
	return emp.name


def find_day(employee, day_type, start_back=35):
	day = getdate(add_days(today(), -start_back))
	shift = get_shift(frappe._dict(employee=employee, log_date=day, shift=None))
	for _ in range(30):
		if get_day_type(employee, day, shift) == day_type:
			return day
		day = add_days(day, 1)
	return None


class TestMarkAbsent(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		frappe.flags.mute_emails = True
		cls.emp = make_employee("1")
		cls.no_shift = make_employee("2")
		frappe.db.set_value("Employee", cls.no_shift, "default_shift", None)  # new employees get the General Shift
		cls.day = find_day(cls.emp, "Working Day")
		cls.late = make_employee("3", date_of_joining=add_days(cls.day, 1)) if cls.day else None

	@classmethod
	def tearDownClass(cls):
		frappe.flags.mute_emails = False
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		if not self.day:
			self.skipTest("no working day found on the holiday list")
		frappe.db.savepoint("pabs")

	def tearDown(self):
		frappe.db.rollback(save_point="pabs")

	def attendance(self, employee=None, day=None):
		return frappe.db.get_value(
			"Attendance",
			{"employee": employee or self.emp, "attendance_date": day or self.day, "docstatus": ["!=", 2]},
			"status",
		)

	def test_working_day_without_checkin_is_absent(self):
		self.assertTrue(absent.needs_absent(self.emp, self.day))
		self.assertEqual(absent.mark_absent_for_day(self.day, employees=[self.emp]), [self.emp])
		self.assertEqual(self.attendance(), "Absent")
		log = frappe.db.get_value("Session Log", {"employee": self.emp, "log_date": self.day}, ["attendance_status"], as_dict=True)
		self.assertEqual(log.attendance_status, "Absent")

	def test_only_once(self):
		absent.mark_absent_for_day(self.day, employees=[self.emp])
		self.assertFalse(absent.needs_absent(self.emp, self.day))
		self.assertEqual(absent.mark_absent_for_day(self.day, employees=[self.emp]), [])
		self.assertEqual(frappe.db.count("Attendance", {"employee": self.emp, "attendance_date": self.day}), 1)

	def test_checkin_in_window_skips(self):
		window = get_shift_window(self.day, get_shift(frappe._dict(employee=self.emp, log_date=self.day, shift=None)))
		frappe.get_doc(
			{"doctype": "Employee Checkin", "employee": self.emp, "log_type": "IN", "time": window.start + timedelta(minutes=5)}
		).insert(ignore_permissions=True)
		self.assertFalse(absent.needs_absent(self.emp, self.day))

	def test_weekly_off_or_holiday_skips(self):
		off = find_day(self.emp, "Weekly Off")
		if not off:
			self.skipTest("no weekly off on the holiday list")
		self.assertFalse(absent.needs_absent(self.emp, off))

	def test_existing_attendance_skips(self):
		frappe.get_doc(
			{"doctype": "Attendance", "employee": self.emp, "attendance_date": self.day, "status": "Present",
			 "company": frappe.db.get_value("Employee", self.emp, "company")}
		).insert(ignore_permissions=True)
		self.assertFalse(absent.needs_absent(self.emp, self.day))

	def test_no_shift_skips(self):
		self.assertFalse(absent.needs_absent(self.no_shift, self.day))

	def test_window_still_open_skips(self):
		window = get_shift_window(self.day, get_shift(frappe._dict(employee=self.emp, log_date=self.day, shift=None)))
		self.assertFalse(absent.needs_absent(self.emp, self.day, now=window.actual_end - timedelta(minutes=1)))
		self.assertTrue(absent.needs_absent(self.emp, self.day, now=window.actual_end + timedelta(minutes=1)))

	def test_not_before_joining_or_after_relieving(self):
		self.assertNotIn(self.late, absent.employees_on(self.day))
		self.assertIn(self.emp, absent.employees_on(self.day))

	def test_setting_off_does_nothing(self):
		off = frappe._dict(mark_absent_without_checkin=False)
		with patch.object(absent, "get_session_log_settings", return_value=off), patch.object(absent, "mark_absent_for_day") as run:
			absent.mark_absent_without_checkin()
		run.assert_not_called()

	def test_job_covers_last_two_days(self):
		on = frappe._dict(mark_absent_without_checkin=True)
		with patch.object(absent, "get_session_log_settings", return_value=on), patch.object(absent, "mark_absent_for_day") as run:
			absent.mark_absent_without_checkin()
		self.assertEqual([getdate(c.args[0]) for c in run.call_args_list], [getdate(add_days(today(), -2)), getdate(add_days(today(), -1))])
