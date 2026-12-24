# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Access tokens of the mobile app (api/mobile.py login / logout).

A token is a Frappe OAuth Bearer Token of the OAuth Client APP_NAME, one per login, so a user can be signed
in on more than one phone. The app sends it as "Authorization: Bearer <token>" and Frappe signs the user in
for that request, with the user's own rights. It stops working when:

    it is TOKEN_DAYS old, or the app logs out
    a System Manager sets the OAuth Bearer Token to Revoked
    the user is disabled, or the employee is Inactive / Suspended / Left / relieved
    the password is changed (the token ends with a mark of the password it was made with)

The password checks are Frappe's own (LoginManager): failed-attempt lock, two-factor code, password expiry,
allowed IPs and login hours, and the on_login hooks (setup/employee_exit.py).
"""

import hashlib
import hmac

import frappe
from frappe import _
from frappe.auth import validate_ip_address
from frappe.core.doctype.activity_log.activity_log import add_authentication_log
from frappe.twofactor import authenticate_for_2factor, confirm_otp_token, get_cached_user_pass, should_run_2fa
from frappe.utils import add_to_date, cint, now_datetime

APP_NAME = "Alantech Mobile App"
PREFIX = "alt-"
TOKEN_DAYS = 30
TOKEN = "OAuth Bearer Token"


# ------------------------------------------------------------------------------------------- login
def authenticate():
	"""Check usr / pwd (or otp / tmp_id) of the request. Returns (user, None), or (None, two-factor details)."""
	manager = frappe.local.login_manager
	session_user = manager.user
	try:
		manager.run_trigger("before_login")
		if frappe.get_system_settings("disable_user_pass_login"):
			frappe.throw(_("Login with username and password is not allowed."), frappe.AuthenticationError)
		try:
			manager.authenticate(*get_cached_user_pass())
		except frappe.AuthenticationError:
			# only said after a correct password
			if frappe.local.response.get("message") == "User disabled or missing":
				frappe.local.response["message"] = _("Your account is inactive. Please contact Administrator.")
			raise
		except frappe.SecurityException:
			raise frappe.TooManyRequestsError  # 429, not 500: locked after failed attempts, the text is already set
		user = manager.user

		if should_run_2fa(user):
			authenticate_for_2factor(user)
			if not confirm_otp_token(manager):
				response = frappe.local.response
				return None, {
					"otp_required": True,
					"tmp_id": response.pop("tmp_id", None),
					"verification": response.pop("verification", None),
				}
		if manager.force_user_to_reset_password():
			frappe.throw(
				_("Your password has expired. Please set a new one in the ERP and sign in again."),
				frappe.AuthenticationError,
			)
		manager.run_trigger("on_login")
		validate_ip_address(user)
		manager.validate_hour()
		return user, None
	finally:
		manager.user = session_user  # no web session is made


def issue_token(user):
	"""(access token, expiry time)"""
	if cint(frappe.db.get_system_setting("deny_multiple_sessions")):
		frappe.db.set_value(TOKEN, {"user": user, "client": client(), "status": "Active"}, "status", "Revoked")
	secret = frappe.generate_hash(length=48)
	seconds = TOKEN_DAYS * 24 * 60 * 60
	expires = add_to_date(now_datetime(), seconds=seconds).replace(microsecond=0)
	doc = frappe.get_doc(
		{
			"doctype": TOKEN,
			"client": client(),
			"user": user,
			"scopes": "all",
			"access_token": f"{PREFIX}{secret}.{_password_mark(user, secret)}",
			"expires_in": seconds,
			"expiration_time": expires,
			"status": "Active",
		}
	).insert(ignore_permissions=True)
	frappe.db.set_value(
		"User", user, {"last_login": now_datetime(), "last_ip": frappe.local.request_ip}, update_modified=False
	)
	add_authentication_log(_("{0} signed in to the mobile app").format(user), user)
	return doc.access_token, expires


def revoke_current_token():
	token = _request_token()
	if token and frappe.db.get_value(TOKEN, token, "user") == frappe.session.user:
		frappe.db.set_value(TOKEN, token, "status", "Revoked")
		add_authentication_log(
			_("{0} signed out of the mobile app").format(frappe.session.user), frappe.session.user, operation="Logout"
		)


def client():
	name = frappe.db.get_value("OAuth Client", {"app_name": APP_NAME})
	return name or create_client()


def create_client():
	"""The tokens' OAuth Client. It is not used to sign in through a browser, so the address is only a placeholder."""
	doc = frappe.get_doc(
		{
			"doctype": "OAuth Client",
			"app_name": APP_NAME,
			"scopes": "all",
			"default_redirect_uri": "http://localhost",
			"redirect_uris": "http://localhost",
			"grant_type": "Authorization Code",
			"response_type": "Code",
		}
	).insert(ignore_permissions=True)
	return doc.name


# ----------------------------------------------------------------------------------- every request
def check_token():
	"""hooks auth_hooks, after Frappe has accepted the token: a changed password or an employee who may not
	sign in ends it. Guest here makes Frappe answer 401."""
	token = _request_token()
	if not token or frappe.session.user == "Guest":
		return
	from alantech_erp.setup.employee_exit import login_block_reason

	user = frappe.session.user
	secret, _dot, mark = token.removeprefix(PREFIX).partition(".")
	if not hmac.compare_digest(mark.encode(), _password_mark(user, secret).encode()) or login_block_reason(user):
		frappe.set_user("Guest")


def _request_token():
	parts = (frappe.get_request_header("Authorization") or "").split(" ")
	if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].startswith(PREFIX):
		return parts[1]
	return None


def _password_mark(user, secret):
	stored = frappe.db.sql(
		"select `password` from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'", user
	)
	key = (stored[0][0] if stored else "") or ""
	return hmac.new(key.encode(), secret.encode(), hashlib.sha256).hexdigest()[:32]
