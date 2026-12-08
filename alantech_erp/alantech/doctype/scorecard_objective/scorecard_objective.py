# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Scorecard Objective: one objective of a Balanced Scorecard, as its own record so that Goal and
Appraisal KRA can link to it. Created, updated and deleted only by the Balanced Scorecard it
belongs to (balanced_scorecard.sync_objectives); nobody creates or edits it directly."""

from frappe.model.document import Document


class ScorecardObjective(Document):
	pass
