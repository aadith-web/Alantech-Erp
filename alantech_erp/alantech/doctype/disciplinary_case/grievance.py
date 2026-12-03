# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Grievances on a Disciplinary Case (ClickUp https://app.clickup.com/t/14yr2e58rwy).

- HRMS's Employee Grievance gets a "Disciplinary Case" link (alt_disciplinary_case, execute()).
  A grievance on a case is raised by the employee the case is about (HR may enter it for them);
  Grievance Against is filled with the case. The employee's picker lists their own cases, even
  while the case itself is still hidden from them (case_query).
- The conversation stays in the case record: raising the grievance, every status change and every
  comment on the grievance are copied to the case's timeline. The case's Connections list its
  grievances.

Hooks (hooks.py): doc_events Employee Grievance before_validate / validate / after_insert /
on_update / on_update_after_submit, Comment after_insert; doctype_js Employee Grievance;
after_migrate -> disciplinary_case.execute -> execute here.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import strip_html

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc

GRIEVANCE = "Employee Grievance"
FIELD = "alt_disciplinary_case"
GRIEVANCE_TYPE = "Disciplinary"

CUSTOM_FIELDS = {
	GRIEVANCE: [
		{
			"fieldname": FIELD,
			"fieldtype": "Link",
			"label": "Disciplinary Case",
			"options": dc.DOCTYPE,
			"insert_after": "raised_by",
			"search_index": 1,
			"description": "A grievance about a disciplinary case: it is recorded on the case.",
		}
	]
}


class GrievanceError(frappe.ValidationError):
	pass


def case_of(grievance):
	return grievance.get(FIELD)


def before_validate(doc, method=None):
	"""Grievance Against = the case, so the employee need not pick it twice."""
	case = case_of(doc)
	if case and not doc.grievance_against:
		doc.grievance_against_party = dc.DOCTYPE
		doc.grievance_against = case
	if case and not doc.grievance_type and frappe.db.exists("Grievance Type", GRIEVANCE_TYPE):
		doc.grievance_type = GRIEVANCE_TYPE


def validate(doc, method=None):
	case = case_of(doc)
	if not case:
		return
	employee = frappe.db.get_value(dc.DOCTYPE, case, "employee")
	if not employee:
		frappe.throw(_("Disciplinary Case {0} does not exist.").format(case), GrievanceError)
	if doc.raised_by != employee:
		frappe.throw(
			_("A grievance on Disciplinary Case {0} must be raised by the employee it is about ({1}).").format(
				case, employee
			),
			GrievanceError,
			title=_("Wrong Employee"),
		)


def after_insert(doc, method=None):
	case = case_of(doc)
	if case:
		add_case_comment(
			case,
			_("Grievance {0} raised by {1}: {2}").format(
				frappe.utils.get_link_to_form(GRIEVANCE, doc.name), doc.employee_name or doc.raised_by, doc.subject
			),
		)


def on_update(doc, method=None):
	case = case_of(doc)
	if not case or doc.is_new() or not doc.has_value_changed("status"):
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	text = _("Grievance {0}: status {1}").format(frappe.utils.get_link_to_form(GRIEVANCE, doc.name), _(doc.status))
	if doc.status == "Resolved" and doc.resolution_detail:
		text += " - " + strip_html(doc.resolution_detail)
	add_case_comment(case, text)


def comment_after_insert(comment, method=None):
	"""A comment on a grievance about a case is also kept on the case."""
	if comment.comment_type != "Comment" or comment.reference_doctype != GRIEVANCE:
		return
	case = frappe.db.get_value(GRIEVANCE, comment.reference_name, FIELD)
	if case:
		add_case_comment(
			case,
			_("On grievance {0}, {1}: {2}").format(
				comment.reference_name, frappe.utils.get_fullname(comment.comment_email or comment.owner),
				comment.content,
			),
		)


def add_case_comment(case, text):
	frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": dc.DOCTYPE,
			"reference_name": case,
			"content": text,
			"comment_email": frappe.session.user,
		}
	).insert(ignore_permissions=True)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def case_query(doctype, txt, searchfield, start, page_len, filters):
	"""Employee Grievance > Disciplinary Case: HR sees the cases of the chosen employee (or all);
	an employee only their own cases (the case itself may still be hidden from them)."""
	user = frappe.session.user
	employee = (filters or {}).get("employee")
	if not dc.is_hr(user):
		own = dc.own_employees(user)
		if not own:
			return []
		employee = employee if employee in own else own[0]
	conditions = {"name": ["like", f"%{txt}%"]}
	if employee:
		conditions["employee"] = employee
	return frappe.get_all(
		dc.DOCTYPE,
		filters=conditions,
		fields=["name", "incident_date"],
		order_by="creation desc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	if not frappe.db.exists("Grievance Type", GRIEVANCE_TYPE):
		frappe.get_doc(
			{"doctype": "Grievance Type", "description": "A grievance about a disciplinary case."}
		).insert(ignore_permissions=True, set_name=GRIEVANCE_TYPE)
