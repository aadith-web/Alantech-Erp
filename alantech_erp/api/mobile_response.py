# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""One shape for every answer of the mobile app's API (api/mobile.py), refused calls too:

    {"data": {...} or null, "message": "text to show", "status_code": 200, "success": true}

hooks after_request, so it also covers what Frappe refuses before the method runs: an ended token, a missing
parameter, a wrong request type. status_code is the HTTP status. Other API calls are not touched."""

import json

import frappe
from frappe import _
from frappe.utils import cstr, strip_html

PATHS = ("/api/method/alantech_erp.api.mobile.", "/api/v1/method/alantech_erp.api.mobile.")

DONE = {
	"login": "Login successful",
	"logout": "Logout successful",
	"check_in": "Checked in successfully",
	"check_out": "Checked out successfully",
	"apply_leave": "Leave request submitted",
	"approve_leave": "Leave request approved",
	"reject_leave": "Leave request rejected",
	"mark_notifications_read": "Notifications marked as read",
}
REFUSED = {
	401: "Your session has ended. Please sign in again.",
	403: "You are not allowed to do this.",
	404: "Not found.",
	429: "Too many attempts. Please try again later.",
}


def wrap(response=None, request=None):
	path = getattr(request, "path", "") or ""
	prefix = next((p for p in PATHS if path.startswith(p)), None)
	if not prefix or response is None or request.method == "OPTIONS":
		return
	method = path[len(prefix) :].strip("/")
	status = response.status_code
	try:
		body = json.loads(response.get_data(as_text=True) or "{}")
	except ValueError:
		body = {}
	if not isinstance(body, dict):
		body = {}

	if status < 400:
		data = body.get("message")
		message = _(DONE.get(method, "Success"))
		if isinstance(data, dict) and data.get("otp_required"):
			message = _("Enter the verification code")
	else:
		data, message = None, _refusal(body, status, method)
	response.set_data(
		json.dumps(
			{"data": data, "message": message, "status_code": status, "success": status < 400}, ensure_ascii=False
		)
	)
	response.mimetype = "application/json"


def _refusal(body, status, method):
	if status >= 500:  # details are in the Error Log, not for the phone
		return _("Something went wrong. Please try again.")
	if status == 403 and frappe.session.user == "Guest" and method != "login":
		return _("Please sign in.")
	texts = [_server_message(m) for m in _loads(body.get("_server_messages"))]
	texts = [t for t in texts if t]
	if texts:
		return texts[-1]
	if isinstance(body.get("message"), str) and body["message"].strip():
		return _plain(body["message"])
	return _(REFUSED.get(status, "The request was refused. Please check it and try again."))


def _server_message(item):
	item = _loads(item) if isinstance(item, str) else item
	return _plain(item.get("message") if isinstance(item, dict) else item)


def _plain(text):
	return " ".join(strip_html(cstr(text).replace("<br>", " ").replace("</li>", " ")).split())


def _loads(text):
	try:
		return json.loads(text) if text else []
	except ValueError:
		return []
