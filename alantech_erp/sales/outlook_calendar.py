"""Outlook calendar sync for Sales Activity meetings (CRM C10).

A meeting is pushed to the activity owner's own Outlook calendar through Microsoft Graph. It uses the
Outlook mailbox that the owner connected with Frappe Cloud's one-click sign-in (Calendars granted).

  Save     -> create the Outlook event, or update it when it already exists
  Cancel   -> delete the Outlook event
  Trash    -> delete the Outlook event

An Online meeting with no link gets a Teams link, which is copied to Location / Link. Sync runs in a
background job after the save commits, and failures are logged to Error Log without blocking the save.
"""

import frappe
import requests
from frappe.utils import get_datetime, get_system_timezone

GRAPH_EVENTS = "https://graph.microsoft.com/v1.0/me/events"
DOCTYPE = "Sales Activity"
MEETING = "Meeting"
CANCELLED = "Cancelled"
OUTLOOK_SERVICE = "Outlook.com"
TIMEOUT = 20


# --------------------------------------------------------------------------- queueing (called from sales/activity.py)
def queue_sync(doc):
	"""on_update: create or update the meeting in Outlook after the save commits."""
	if doc.activity_type != MEETING:
		return
	if doc.meeting_mode == "Online" and not doc.location and doc.status != CANCELLED:
		# an Online meeting without a link gets its Teams link now, so the form shows it after save
		sync_meeting(doc.name)
		return
	frappe.enqueue(
		"alantech_erp.sales.outlook_calendar.sync_meeting",
		activity=doc.name,
		queue="short",
		enqueue_after_commit=True,
	)


def queue_delete(doc):
	"""on_trash: remove the Outlook event of a deleted meeting."""
	if doc.activity_type == MEETING and doc.outlook_event_id and doc.activity_owner:
		frappe.enqueue(
			"alantech_erp.sales.outlook_calendar.delete_event",
			user=doc.activity_owner,
			event_id=doc.outlook_event_id,
			queue="short",
			enqueue_after_commit=True,
		)


# --------------------------------------------------------------------------- background jobs
def sync_meeting(activity):
	try:
		doc = frappe.get_doc(DOCTYPE, activity)
		if doc.activity_type != MEETING or not doc.activity_owner:
			return
		if doc.status == CANCELLED:
			if doc.outlook_event_id:
				delete_event(doc.activity_owner, doc.outlook_event_id)
				frappe.db.set_value(DOCTYPE, doc.name, "outlook_event_id", None, update_modified=False)
			return

		headers = _auth_headers(doc.activity_owner)
		if not headers:
			return  # the owner has not connected an Outlook mailbox

		payload = _payload(doc)
		if doc.outlook_event_id:
			res = requests.patch(f"{GRAPH_EVENTS}/{doc.outlook_event_id}", json=payload, headers=headers, timeout=TIMEOUT)
			if res.status_code != 404:  # 404: deleted in Outlook, so create it again below
				res.raise_for_status()
				return

		res = requests.post(GRAPH_EVENTS, json=payload, headers=headers, timeout=TIMEOUT)
		res.raise_for_status()
		event = res.json()
		updates = {"outlook_event_id": event.get("id")}
		join_url = (event.get("onlineMeeting") or {}).get("joinUrl")
		if join_url and not doc.location:
			updates["location"] = join_url  # the Teams link goes to Location / Link (shown on the timeline)
		frappe.db.set_value(DOCTYPE, doc.name, updates, update_modified=False)
	except Exception:
		frappe.log_error(title="Outlook calendar sync", message=frappe.get_traceback())


def delete_event(user, event_id):
	try:
		headers = _auth_headers(user)
		if not headers:
			return
		res = requests.delete(f"{GRAPH_EVENTS}/{event_id}", headers=headers, timeout=TIMEOUT)
		if res.status_code not in (204, 404):  # 404: already gone
			res.raise_for_status()
	except Exception:
		frappe.log_error(title="Outlook calendar delete", message=frappe.get_traceback())


# --------------------------------------------------------------------------- helpers
def _auth_headers(user):
	"""Bearer header of the Outlook mailbox this user connected, refreshed when expired."""
	app_name = frappe.db.get_value(
		"Email Account",
		{"connected_user": user, "service": OUTLOOK_SERVICE, "connected_app": ["is", "set"]},
		"connected_app",
	)
	if not app_name:
		return None
	token = frappe.get_doc("Connected App", app_name).get_active_token(user=user)
	if not token:
		return None
	return {**token.get_auth_header(), "Content-Type": "application/json"}


def _fmt(value):
	return get_datetime(value).strftime("%Y-%m-%dT%H:%M:%S")


def _payload(doc):
	tz = get_system_timezone()
	location = doc.location or ""
	# Teams link only when the meeting is Online and has no link of its own
	teams = doc.meeting_mode == "Online" and not location
	payload = {
		"subject": doc.subject,
		"body": {"contentType": "text", "content": doc.description or doc.summary or ""},
		"start": {"dateTime": _fmt(doc.activity_date), "timeZone": tz},
		"end": {"dateTime": _fmt(doc.ends_on or doc.activity_date), "timeZone": tz},
		"location": {"displayName": location},
		"isOnlineMeeting": teams,
		"attendees": _attendees(doc),
	}
	if teams:
		payload["onlineMeetingProvider"] = "teamsForBusiness"
	return payload


def _attendees(doc):
	out = []
	for row in doc.get("attendees") or []:
		email = frappe.db.get_value("User", row.user, "email") if row.user else None
		if email and email != doc.activity_owner:
			out.append({"emailAddress": {"address": email}, "type": "required"})
	return out
