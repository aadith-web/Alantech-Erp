# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Balanced Scorecard setup (ClickUp 14yr2e58rx2). Runs from after_migrate.

* The four classic perspectives, created only when missing (HR may rename or add more).
* Goal > Scorecard Objective: links a goal to an objective of its Appraisal Cycle's scorecard
  (picker in public/js/goal.js, checked by validate_goal). Weights and targets: ClickUp 14yr2e58rx3.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

DEFAULT_PERSPECTIVES = {
	"Financial": "How the business performs for its owners: revenue, profit, cost.",
	"Customer": "How customers see us: satisfaction, retention, market share.",
	"Internal Process": "What we must do well inside: quality, delivery, efficiency.",
	"Learning & Growth": "People, skills, systems and culture that drive improvement.",
}

CUSTOM_FIELDS = {
	"Goal": [
		{
			"fieldname": "alt_scorecard_objective",
			"label": "Scorecard Objective",
			"fieldtype": "Link",
			"options": "Scorecard Objective",
			"insert_after": "kra",
			# required on a top-level goal, copied from the parent on a sub-goal (setup/goal_kpi.py)
			"mandatory_depends_on": "eval:!doc.parent_goal",
			"read_only_depends_on": "eval:doc.parent_goal",
			"description": "An objective of the Balanced Scorecard of this goal's Appraisal Cycle",
		},
	],
}


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	for name, description in DEFAULT_PERSPECTIVES.items():
		if not frappe.db.exists("Scorecard Perspective", name):
			frappe.get_doc(
				{"doctype": "Scorecard Perspective", "perspective_name": name, "description": description}
			).insert(ignore_permissions=True)


def validate_goal(doc, method=None):
	"""Goal validate: the objective must belong to the goal's Appraisal Cycle (when it has one)."""
	if not doc.get("alt_scorecard_objective") or not doc.appraisal_cycle:
		return
	cycle = frappe.db.get_value("Scorecard Objective", doc.alt_scorecard_objective, "appraisal_cycle")
	if cycle != doc.appraisal_cycle:
		frappe.throw(
			_("Scorecard Objective {0} belongs to Appraisal Cycle {1}, not {2}.").format(
				frappe.bold(doc.alt_scorecard_objective), frappe.bold(cycle), frappe.bold(doc.appraisal_cycle)
			),
			title=_("Wrong Appraisal Cycle"),
		)
