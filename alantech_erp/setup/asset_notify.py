# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The employee is told what happens with their assets, in the bell (and by email as their settings say).

HRMS tells HR about a new request; nobody told the employee that it was approved or rejected, or that an asset
was given to them or taken back.

  request   approved (asset given, or waiting for a free one), rejected with the reason, return received
  handover  made without a request (Issue / Receipt)
  movement  Assign asset on the employee profile

Nothing is sent to the user who did it, to a disabled user or to an employee without a login.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html


def notify_employee(employee, doctype, name, subject, message=None):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	user = frappe.db.get_value("Employee", employee, "user_id")
	if not user or user == frappe.session.user:
		return
	email = frappe.db.get_value("User", {"name": user, "enabled": 1}, "email")
	if not email:
		return
	enqueue_create_notification(
		[email],
		{
			"type": "Alert",
			"document_type": doctype,
			"document_name": name,
			"subject": subject,
			"email_content": message or subject,
			"from_user": frappe.session.user,
		},
	)


def _label(asset, qty=1):
	name = frappe.db.get_value("Asset", asset, "asset_name") or asset
	text = name if name == asset else f"{name} ({asset})"
	return escape_html(text + (f" \u00d7 {cint(qty)}" if cint(qty) > 1 else ""))


def notify_request(doc):
	"""Asset Request on_submit"""
	message = None
	if doc.status == "Rejected":
		what = _("return of {0}").format(_label(doc.asset)) if doc.request_type == "Return" else escape_html(doc.asset_category or "")
		subject = _("Your asset request was rejected: {0}").format(what)
		message = _("Reason: {0}").format(escape_html(doc.rejection_reason or "-"))
	elif doc.request_type == "Return":
		subject = _("Your return was accepted: {0}").format(_label(doc.asset, doc.get("alt_return_qty")))
		if doc.get("alt_condition") == "Damaged":
			message = _("Received as Damaged: {0}").format(escape_html(doc.alt_damage_details or ""))
	elif doc.get("alt_issue_asset"):
		return notify_given(doc, doc.alt_issue_asset)
	else:
		subject = _("Your asset request was approved: {0}. You get it when one is free.").format(escape_html(doc.asset_category or ""))
	notify_employee(doc.employee, doc.doctype, doc.name, subject, message)


def notify_given(request, asset):
	notify_employee(request.employee, request.doctype, request.name, _("Asset given to you: {0}").format(_label(asset)))


def notify_handover(handover):
	assets = ", ".join(_label(row.asset, row.qty) for row in handover.items)
	subject = _("Asset given to you: {0}") if handover.transaction_type == "Issue" else _("Asset received back from you: {0}")
	notify_employee(handover.employee, handover.doctype, handover.name, subject.format(assets))


def notify_movement(movement):
	"""An employee cannot open an Asset Movement: their own record, which lists the asset"""
	for employee in {row.to_employee for row in movement.assets if row.to_employee}:
		assets = ", ".join(_label(row.asset) for row in movement.assets if row.to_employee == employee)
		notify_employee(employee, "Employee", employee, _("Asset given to you: {0}").format(assets))
