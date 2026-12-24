# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Mobile app API (api/mobile.py). Rows are written straight to the database and rolled back.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_mobile_api
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, get_datetime, today
from frappe.utils.password import update_password
from werkzeug.wrappers import Response

from alantech_erp.api import mobile, mobile_auth, mobile_response

P = "_T-MOB"
EMP, BOSS = f"{P}-EMP", f"{P}-BOSS"
USER, BOSS_USER = "mob-emp@example.com", "mob-boss@example.com"


def raw(doctype, name, **values):
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.name = name
	doc.db_insert()
	return doc


class TestMobileAPI(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("mobile_api")
		self.addCleanup(frappe.db.rollback, save_point="mobile_api")
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_value("Company", {})
		for user in (USER, BOSS_USER):
			raw("User", user, email=user, first_name="Mob", full_name=user, enabled=1, user_type="System User")
			raw("Has Role", f"{user}-r", parent=user, parenttype="User", parentfield="roles", role="Employee")
		raw("Employee", BOSS, employee=BOSS, employee_name="Boss", company=self.company, status="Active", user_id=BOSS_USER)
		raw("Employee", EMP, employee=EMP, employee_name="Emp", employee_number="MOB-77", company=self.company,
			status="Active", user_id=USER, reports_to=BOSS, leave_approver=BOSS_USER, gender="Male")

	def punch(self, time, log_type):
		raw("Employee Checkin", frappe.generate_hash(), employee=EMP, time=time, log_type=log_type)

	def leave(self, name, **values):
		return raw("Leave Application", f"{P}-{name}", **{"employee": EMP, "employee_name": "Emp",
			"leave_type": "Casual Leave", "from_date": today(), "to_date": today(), "total_leave_days": 1,
			"status": "Open", "posting_date": today(), "company": self.company, "leave_approver": BOSS_USER,
			"workflow_state": "Pending", **values})

	def test_only_an_active_employee(self):
		frappe.db.set_value("Employee", EMP, "status", "Suspended", update_modified=False)
		frappe.set_user(USER)
		self.assertRaises(frappe.PermissionError, mobile.get_home)
		self.assertRaises(frappe.PermissionError, mobile.get_profile)

	def test_today(self):
		day = add_days(today(), -1)
		at = get_datetime(f"{today()} 02:00:00")
		with patch.object(mobile, "now_datetime", return_value=at), patch(
			"alantech_erp.api.checkin_reminder.now_datetime", return_value=at
		):
			self.assertEqual(mobile._today(EMP)["status"], "Not Checked In")
			self.punch(f"{day} 20:00:00", "IN")  # night shift: still open after midnight
			now = mobile._today(EMP)
		self.assertEqual((now["status"], now["date"], now["total_hours_text"]), ("Checked In", str(day), "06h 00m"))
		self.assertEqual((now["can_check_in"], now["can_check_out"], now["check_out"]), (False, True, None))

	def test_missed_check_out(self):
		self.punch(f"{add_days(today(), -5)} 09:00:00", "IN")
		frappe.set_user(USER)
		now = mobile._today(EMP)
		self.assertEqual(
			(now["status"], now["can_check_in"], now["can_check_out"]), ("Check-out Missing", False, False)
		)
		self.assertTrue(now["missing_checkout_date"])

	def test_history(self):
		for time, kind in (("2025-03-03 09:00", "IN"), ("2025-03-03 13:00", "OUT"), ("2025-03-03 14:00", "IN"),
			("2025-03-03 18:30", "OUT"), ("2025-03-04 22:00", "IN"), ("2025-03-05 06:00", "OUT"),
			("2025-03-31 22:00", "IN"), ("2025-04-01 06:00", "OUT"), ("2025-04-01 09:00", "IN")):
			self.punch(time + ":00", kind)
		raw("Attendance", f"{P}-A", employee=EMP, attendance_date="2025-03-03", status="Present", docstatus=1,
			company=self.company)
		raw("Attendance", f"{P}-B", employee=EMP, attendance_date="2025-03-10", status="On Leave",
			leave_type="Casual Leave", docstatus=1, company=self.company)
		frappe.set_user(USER)
		data = mobile.get_attendance_history("2025-03")
		self.assertEqual([(d["date"], d["status"], d["total_hours_text"]) for d in data["days"]], [
			("2025-03-31", "Pending", "08h 00m"),
			("2025-03-10", "On Leave", "00h 00m"),
			("2025-03-04", "Pending", "08h 00m"),
			("2025-03-03", "Present", "08h 30m"),
		])
		self.assertEqual((data["present_days"], data["average_hours_text"]), (1, "08h 10m"))
		self.assertRaises(frappe.ValidationError, mobile.get_attendance_history, "March")

	def test_punch_refusals(self):
		frappe.set_user(USER)
		self.assertRaisesRegex(frappe.ValidationError, "Face not verified", mobile.check_in, 0)
		self.assertRaisesRegex(frappe.ValidationError, "JPEG or PNG", mobile.check_in, 1, photo="aGVsbG8=")
		self.assertRaisesRegex(frappe.ValidationError, "location", mobile.check_in, 1, 95, 10)
		self.assertFalse(frappe.db.count("Employee Checkin", {"employee": EMP}))

	def test_approvals_are_the_approvers_own(self):
		self.leave("MINE")
		self.leave("NEXT", workflow_state="Pending HR Approval")
		self.leave("DONE", docstatus=1, status="Approved", workflow_state="Approved")
		self.leave("OTHER", leave_approver="Administrator")

		def names(result):
			return {r["name"].removeprefix(f"{P}-") for r in result["requests"]}

		def actions(doc):
			return {"Approve", "Reject"} if doc.workflow_state == "Pending" else set()

		frappe.set_user(BOSS_USER)
		with patch.object(mobile, "_actions", side_effect=actions):
			self.assertEqual(names(mobile.get_approvals("Pending")), {"MINE"})
			self.assertEqual(names(mobile.get_approvals("Approved")), {"DONE"})
			everything = mobile.get_approvals("All")
		self.assertEqual((names(everything), everything["pending_count"]), ({"MINE", "NEXT", "DONE"}, 1))
		self.assertEqual([r["name"] for r in everything["requests"] if r["can_approve"]], [f"{P}-MINE"])
		self.assertTrue(mobile.get_home()["is_approver"])
		frappe.set_user(USER)
		self.assertEqual(mobile.get_approvals("All")["requests"], [])
		self.assertRaises(frappe.ValidationError, mobile.approve_leave, f"{P}-MINE")

	def test_notifications_are_the_users_own(self):
		for i, user in enumerate((USER, USER, BOSS_USER)):
			raw("Notification Log", f"{P}-N{i}", for_user=user, subject="<b>Policy</b> updated", read=0)
		frappe.set_user(USER)
		data = mobile.get_notifications()
		self.assertEqual((data["unread"], data["notifications"][0]["subject"]), (2, "Policy updated"))
		self.assertEqual(mobile.mark_notifications_read([f"{P}-N0", f"{P}-N2"])["unread"], 1)
		self.assertFalse(frappe.db.get_value("Notification Log", f"{P}-N2", "read"))
		self.assertEqual(mobile.mark_notifications_read()["unread"], 0)


class TestMobileLogin(IntegrationTestCase):
	"""Access tokens (api/mobile_auth.py): made for the right user, ended by a password change or an exit."""

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("mobile_login")
		self.addCleanup(frappe.db.rollback, save_point="mobile_login")
		self.addCleanup(frappe.set_user, "Administrator")
		raw("User", USER, email=USER, first_name="Mob", full_name=USER, enabled=1, user_type="System User")
		raw("Employee", EMP, employee=EMP, employee_name="Emp", employee_number="MOB-77", status="Active", user_id=USER,
			company=frappe.db.get_value("Company", {}))
		self.password("first")

	def password(self, value):
		update_password(USER, value)

	def user_after(self, token):
		frappe.set_user(USER)  # as Frappe does when it accepts the token
		with patch.object(frappe, "get_request_header", return_value=f"Bearer {token}"):
			mobile_auth.check_token()
		return frappe.session.user

	def login(self, two_factor=None):
		with patch.object(mobile_auth, "authenticate", return_value=(None if two_factor else USER, two_factor)), patch.object(
			frappe.local, "request_ip", "127.0.0.1"
		):
			return mobile.login()

	def test_login_answer(self):
		answer = self.login()
		self.assertEqual(
			{k: answer[k] for k in ("Email", "UserType", "IsActive", "EmployeeId", "EmployeeNumber", "FullName")},
			{"Email": USER, "UserType": "USER", "IsActive": True, "EmployeeId": EMP, "EmployeeNumber": "MOB-77", "FullName": "Emp"},
		)
		row = frappe.db.get_value("OAuth Bearer Token", answer["access_token"], ["user", "status"])
		self.assertEqual(row, (USER, "Active"))
		self.assertEqual(self.user_after(answer["access_token"]), USER)

	def test_no_token_without_an_employee_or_the_second_factor(self):
		self.assertEqual(self.login(two_factor={"otp_required": True}), {"otp_required": True})
		frappe.db.set_value("Employee", EMP, "status", "Left", update_modified=False)
		self.assertRaises(frappe.PermissionError, self.login)
		self.assertFalse(frappe.db.count("OAuth Bearer Token", {"user": USER}))

	def test_token_ends(self):
		token = self.login()["access_token"]
		self.assertEqual(self.user_after(token[:-1] + ("0" if token[-1] != "0" else "1")), "Guest")
		frappe.db.set_value("Employee", EMP, "relieving_date", today(), update_modified=False)
		self.assertEqual(self.user_after(token), "Guest")
		frappe.db.set_value("Employee", EMP, "relieving_date", None, update_modified=False)
		self.assertEqual(self.user_after(token), USER)
		self.password("second")
		self.assertEqual(self.user_after(token), "Guest")

	def test_logout_ends_this_token_only(self):
		here, other = self.login()["access_token"], self.login()["access_token"]
		frappe.set_user(USER)
		with patch.object(frappe, "get_request_header", return_value=f"Bearer {here}"):
			mobile.logout()
		status = [frappe.db.get_value("OAuth Bearer Token", t, "status") for t in (here, other)]
		self.assertEqual(status, ["Revoked", "Active"])


class TestMobileAnswers(IntegrationTestCase):
	"""api/mobile_response.py: the same four keys for every answer."""

	def wrap(self, method, body, status=200, path="/api/method/alantech_erp.api.mobile."):
		response = Response(json.dumps(body) if not isinstance(body, str) else body, status=status, mimetype="application/json")
		mobile_response.wrap(response=response, request=frappe._dict(path=path + method, method="POST"))
		return response.get_data(as_text=True)

	def check(self, method, body, status, data, message):
		self.assertEqual(
			json.loads(self.wrap(method, body, status)),
			{"data": data, "message": message, "status_code": status, "success": status < 400},
		)

	def test_success(self):
		self.check("login", {"message": {"access_token": "x"}}, 200, {"access_token": "x"}, "Login successful")
		self.check("login", {"message": {"otp_required": True}}, 200, {"otp_required": True}, "Enter the verification code")
		self.check("get_home", {"message": {"a": 1}}, 200, {"a": 1}, "Success")

	def test_refused(self):
		messages = json.dumps([json.dumps({"message": "First"}), json.dumps({"message": "Use <b>IN</b><br>first"})])
		self.check("check_in", {"_server_messages": messages, "exc": "trace"}, 417, None, "Use IN first")
		self.check("login", {"message": "Invalid login credentials"}, 401, None, "Invalid login credentials")
		self.check("get_home", {"exc_type": "AuthenticationError"}, 401, None, "Your session has ended. Please sign in again.")
		self.check("get_home", {"_server_messages": messages}, 500, None, "Something went wrong. Please try again.")
		self.check("get_home", "<html>", 404, None, "Not found.")

	def test_other_calls_are_not_touched(self):
		body = {"message": "pong"}
		self.assertEqual(json.loads(self.wrap("ping", body, path="/api/method/")), body)
