# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Competence library (ClickUp 14yr2e58rx4, parent 14yr2e58rx1): a competence and the level expected
at each Employee Grade. Employees of a listed grade pick it as a competence objective on their
Appraisal (setup/appraisal_competence.py). HR Manager maintains it; HR User and Employee read it."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

MIN_LEVEL, MAX_LEVEL = 1, 5


class Competence(Document):
	def validate(self):
		self.competence_name = (self.competence_name or "").strip()
		seen = set()
		for row in self.grade_levels:
			if row.grade in seen:
				frappe.throw(
					_("Row {0}: grade {1} is listed more than once.").format(row.idx, frappe.bold(row.grade)),
					title=_("Duplicate Grade"),
				)
			seen.add(row.grade)
			if not MIN_LEVEL <= cint(row.expected_level) <= MAX_LEVEL:
				frappe.throw(
					_("Row {0}: Expected Level must be from {1} to {2}.").format(row.idx, MIN_LEVEL, MAX_LEVEL),
					title=_("Invalid Level"),
				)
