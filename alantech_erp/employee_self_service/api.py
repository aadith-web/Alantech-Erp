"""Employee Self Service portal: server side of its pages.

get_my_policies: the HR Policies page (employee_self_service/page/employee_policies). The Company
Policies that apply to the signed-in user's own Employee (department, designation, branch, the same
rule as the Company Policy permission query), for every role: in the portal HR reads the policies
that apply to them, and manages all policies from HR & Payroll.
"""

import frappe
from frappe.utils.html_utils import sanitize_html
from frappe.utils import add_days, getdate, nowdate

from alantech_erp.alantech.doctype.company_policy.company_policy import applicability_condition

# "New" / "Updated" badge: effective, or changed, within this many days
RECENT_DAYS = 30


def _badge(row):
	cutoff = getdate(add_days(nowdate(), -RECENT_DAYS))
	if row.effective_date and getdate(row.effective_date) >= cutoff:
		major = (row.version or "1").split(".")[0]
		return "Updated" if major not in ("", "1") else "New"
	if row.last_updated and getdate(row.last_updated) >= cutoff:
		return "Updated"
	return ""


@frappe.whitelist()
def get_my_policies():
	emp = frappe.db.get_value(
		"Employee",
		{"user_id": frappe.session.user, "status": "Active"},
		["name", "department", "designation", "branch"],
		as_dict=True,
	)
	if not emp:
		return {"employee": None, "policies": []}

	rows = frappe.db.sql(
		"select name, policy_title, policy_code, category, version, effective_date, last_updated, summary, "
		"key_points, policy_owner, policy_file from `tabCompany Policy` "
		f"where {applicability_condition(emp)} order by policy_title",
		as_dict=True,
	)
	names = [r.name for r in rows]
	sections = {}
	for s in frappe.get_all(
		"Company Policy Section",
		filters={"parent": ["in", names or [""]], "parenttype": "Company Policy"},
		fields=["parent", "heading", "content"],
		order_by="idx asc",
	):
		sections.setdefault(s.parent, []).append({"heading": s.heading, "content": sanitize_html(s.content or "")})
	actions = {
		c.name: c
		for c in frappe.get_all(
			"Policy Category",
			filters={"name": ["in", list({r.category for r in rows if r.category}) or [""]]},
			fields=["name", "action_label", "action_doctype"],
		)
	}
	out = []
	for r in rows:
		action = actions.get(r.category)
		out.append(
			{
				"name": r.name,
				"title": r.policy_title,
				"code": r.policy_code,
				"category": r.category or "",
				"version": r.version or "",
				"effective_date": r.effective_date,
				"last_updated": r.last_updated,
				"owner": r.policy_owner or "",
				"summary": r.summary or "",
				"key_points": [p.strip() for p in (r.key_points or "").splitlines() if p.strip()],
				"sections": sections.get(r.name, []),
				"file": r.policy_file or "",
				"badge": _badge(r),
				"action": (
					{"label": action.action_label, "doctype": action.action_doctype}
					if action and action.action_label and action.action_doctype
					else None
				),
			}
		)
	return {"employee": emp.name, "policies": out}


# ---------------------------------------------------------------------------------------------
# Appraisal: "Submit Self Appraisal" in the portal and on the HR & Payroll form. The employee rates in a dialog (get_self_appraisal) and submits it in one step
# (submit_self_appraisal): ratings saved, then the workflow action, rolled back together if the
# year-end appraisal rules refuse it (setup/year_end_appraisal.py: every self rating filled).
# ---------------------------------------------------------------------------------------------
SELF_APPRAISAL = "Self Appraisal"
SUBMIT_SELF = "Submit Self Appraisal"
RATED_TABLES = ("alt_kpis", "alt_competences", "self_ratings")


def _own_self_appraisal(appraisal):
	from alantech_erp.setup.appraisal_access import is_appraisee

	doc = frappe.get_doc("Appraisal", appraisal)
	if not is_appraisee(doc.employee, frappe.session.user):
		frappe.throw(
			frappe._("Only {0} can submit this self appraisal.").format(doc.employee_name or doc.employee),
			frappe.PermissionError,
		)
	if doc.docstatus != 0 or doc.get("workflow_state") != SELF_APPRAISAL:
		frappe.throw(
			frappe._("This appraisal is in {0}: the self appraisal has already been submitted.").format(
				frappe._(doc.get("workflow_state") or "")
			),
			title=frappe._("Not in Self Appraisal"),
		)
	# goals approved since the appraisal was last saved: saving adds their KPI rows, so they are rated too
	doc.sync_kpis()
	return doc


def _row_key(table, row):
	"""KPI rows go by their goal: a row added just now has no name yet."""
	return row.goal if table == "alt_kpis" else row.name


@frappe.whitelist()
def get_self_appraisal(appraisal):
	doc = _own_self_appraisal(appraisal)
	return {
		"name": doc.name,
		"cycle": doc.appraisal_cycle,
		"kpis": [
			{"row": _row_key("alt_kpis", r), "label": r.goal_name or r.goal, "target": r.get("target"), "weight": r.get("weight"),
			 "rating": r.get("self_rating") or 0}
			for r in doc.get("alt_kpis") or []
		],
		"competences": [
			{"row": r.name, "label": r.competence, "description": r.get("description"), "weight": r.get("weight"),
			 "rating": r.get("self_rating") or 0}
			for r in doc.get("alt_competences") or []
		],
		"criteria": [
			{"row": r.name, "label": r.criteria, "weight": r.per_weightage, "rating": r.rating or 0}
			for r in doc.get("self_ratings") or []
		],
		"reflections": doc.get("reflections") or "",
	}


@frappe.whitelist(methods=["POST"])
def submit_self_appraisal(appraisal, ratings, reflections=None, draft=False):
	"""ratings: {"alt_kpis": {goal: 1..5}, "alt_competences": {row: 1..5}, "self_ratings": {row: 0..1}}
	draft: only save them, the appraisal stays with the employee."""
	from frappe.model.workflow import apply_workflow

	doc = _own_self_appraisal(appraisal)
	ratings = frappe.parse_json(ratings) or {}
	for table in RATED_TABLES:
		given = ratings.get(table) or {}
		field = "rating" if table == "self_ratings" else "self_rating"
		for row in doc.get(table) or []:
			if _row_key(table, row) in given:
				row.set(field, given[_row_key(table, row)])
	if reflections is not None:
		doc.reflections = reflections
	doc.save()
	if frappe.utils.cint(draft):
		return doc.workflow_state
	return apply_workflow(doc, SUBMIT_SELF).get("workflow_state")
