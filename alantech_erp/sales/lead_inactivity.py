# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Leads without recent tasks or activities.

CRM Settings > Lead Inactivity (fields: setup/lead_inactivity.py)
  Move Leads Without Activity to Inactive   the feature, off until it is ticked
  Inactive After (Days)                     days without any task or activity
  Warn Before (Days)                        the last days of that time, shown amber in the Lead list

A lead's days are counted from the latest of:
  - when it was created, and when its status was last changed (a lead put back to another status by a
    person starts again, it is not moved back the same night)
  - its Sales Activities (calls, meetings, tasks, notes, emails, comments), ToDos and Events
  - emails, comments and notes that have no Sales Activity (made before those existed)
Something planned for a later date counts by that date, so a lead with a meeting next month stays.

move_inactive_leads() runs daily. The status is written directly: a full save would fail on older leads
that lack a field made mandatory since. The lead's timeline says when and why it was moved.
"""

import frappe
from frappe import _
from frappe.utils import cint, create_batch, date_diff, format_date, get_datetime, getdate, now_datetime, nowdate

SETTINGS = "CRM Settings"
ENABLED, DAYS, WARN = "alt_lead_inactivity", "alt_lead_inactive_days", "alt_lead_warning_days"
STATUS_CHANGED_ON = "alt_status_changed_on"
INACTIVE = "Inactive"

# Finished, or parked on purpose: not followed up, so never moved
NOT_WATCHED = (
	INACTIVE, "Converted", "Opportunity", "Quotation", "Lost Quotation",
	"Do Not Contact", "Junk Lead", "Not Qualified", "Contact in Future",
)

# (lead, date) of everything that counts as a task or activity
SOURCES = (
	"""select reference_name, greatest(activity_date, ifnull(completed_on, activity_date),
			if(follow_up_date is not null and follow_up_done = 0 and (activity_type != 'Task' or status = 'Open'), follow_up_date, activity_date))
		from `tabSales Activity`
		where reference_doctype = 'Lead' and status != 'Cancelled' and reference_name in %(names)s""",
	"""select reference_name, if(status = 'Open', greatest(creation, ifnull(`date`, creation)), modified)
		from `tabToDo` where reference_type = 'Lead' and status != 'Cancelled' and reference_name in %(names)s""",
	"""select p.reference_docname, e.starts_on
		from `tabEvent Participants` p join `tabEvent` e on e.name = p.parent and p.parenttype = 'Event'
		where p.reference_doctype = 'Lead' and e.status != 'Cancelled' and p.reference_docname in %(names)s""",
	"""select reference_name, ifnull(communication_date, creation)
		from `tabCommunication`
		where reference_doctype = 'Lead' and communication_type = 'Communication' and reference_name in %(names)s""",
	"""select reference_name, creation
		from `tabComment` where reference_doctype = 'Lead' and comment_type = 'Comment' and reference_name in %(names)s""",
	"""select parent, ifnull(added_on, creation)
		from `tabCRM Note` where parenttype = 'Lead' and ifnull(note, '') != '' and parent in %(names)s""",
)


def get_settings():
	values = frappe.get_cached_doc(SETTINGS)
	return frappe._dict(enabled=cint(values.get(ENABLED)), days=cint(values.get(DAYS)), warn=cint(values.get(WARN)))


def validate_settings(doc, method=None):
	"""CRM Settings validate."""
	if not cint(doc.get(ENABLED)):
		return
	if cint(doc.get(DAYS)) < 1:
		frappe.throw(_("Inactive After (Days) must be 1 or more."), title=_("Lead Inactivity"))
	if not 0 <= cint(doc.get(WARN)) < cint(doc.get(DAYS)):
		frappe.throw(_("Warn Before (Days) must be less than Inactive After (Days)."), title=_("Lead Inactivity"))


def lead_validate(doc, method=None):
	"""Lead validate: a changed status starts the days again."""
	if doc.is_new() or doc.has_value_changed("status"):
		doc.set(STATUS_CHANGED_ON, now_datetime())


def last_activity(leads):
	"""{lead: datetime of its latest task or activity} for rows with name, creation and STATUS_CHANGED_ON."""
	latest = {}
	for lead in leads:
		latest[lead.name] = max(get_datetime(d) for d in (lead.creation, lead.get(STATUS_CHANGED_ON)) if d)
	for names in create_batch(list(latest), 500):
		for query in SOURCES:
			for name, date in frappe.db.sql(query, {"names": names}):
				if date and get_datetime(date) > latest[name]:
					latest[name] = get_datetime(date)
	return latest


def days_left(last, days):
	"""Days until a lead with this latest activity is moved; 0 or less: moved by the next daily run."""
	return cint(days) - max(date_diff(nowdate(), getdate(last)), 0)


def _watched(**filters):
	return frappe.get_all(
		"Lead",
		filters={"status": ["not in", NOT_WATCHED], **filters},
		fields=["name", "status", "creation", STATUS_CHANGED_ON],
	)


def move_inactive_leads():
	"""Daily: leads without any task or activity for the set days become Inactive."""
	settings = get_settings()
	if not settings.enabled or settings.days < 1:
		return []
	leads = _watched()
	latest = last_activity(leads)
	moved = []
	for lead in leads:
		last = latest[lead.name]
		if days_left(last, settings.days) > 0:
			continue
		frappe.db.set_value("Lead", lead.name, {"status": INACTIVE, STATUS_CHANGED_ON: now_datetime()}, update_modified=False)
		frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Info",
				"reference_doctype": "Lead",
				"reference_name": lead.name,
				"content": _("moved this lead from {0} to Inactive: no tasks or activities for {1} days (last on {2})").format(
					_(lead.status), settings.days, format_date(last)
				),
			}
		).insert(ignore_permissions=True)
		moved.append(lead.name)
	return moved


@frappe.whitelist()
def list_state(names):
	"""Lead list colours: {lead: {"state": "inactive"}} or {"state": "warning", "days_left", "last"}; other leads are left out."""
	names = [n for n in (frappe.parse_json(names) or []) if isinstance(n, str)][:500]
	if not names:
		return {}
	leads = frappe.get_list(
		"Lead", filters={"name": ["in", names]}, fields=["name", "status", "creation", STATUS_CHANGED_ON], limit_page_length=0
	)
	result = {lead.name: {"state": "inactive"} for lead in leads if lead.status == INACTIVE}
	settings = get_settings()
	if not settings.enabled or settings.days < 1:
		return result
	for name, last in last_activity([lead for lead in leads if lead.status not in NOT_WATCHED]).items():
		left = days_left(last, settings.days)
		if left <= settings.warn:
			result[name] = {"state": "warning", "days_left": max(left, 0), "last": getdate(last).isoformat()}
	return result


@frappe.whitelist()
def preview(days, warn=0):
	"""CRM Settings: how many leads the days typed in would move at the next daily run, and how many would be amber."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	days, warn = cint(days), cint(warn)
	if days < 1:
		return {"move": 0, "warning": 0}
	left = [days_left(last, days) for last in last_activity(_watched()).values()]
	return {"move": sum(1 for n in left if n <= 0), "warning": sum(1 for n in left if 0 < n <= warn)}
