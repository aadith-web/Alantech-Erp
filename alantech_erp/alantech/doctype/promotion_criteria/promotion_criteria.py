# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Promotion Criteria (ClickUp 14yr2e58rxa): what an employee of a grade needs before an Employee
Promotion out of it. Checked on the promotion by setup/promotion_criteria.py."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

MAX_LEVEL = 5


class PromotionCriteria(Document):
	def validate(self):
		if not 0 <= flt(self.minimum_competence_level) <= MAX_LEVEL:
			frappe.throw(_("Minimum Competence Level must be from 0 to {0}.").format(MAX_LEVEL), title=_("Invalid Level"))
		if flt(self.minimum_years_in_grade) < 0:
			frappe.throw(_("Minimum Years in Grade cannot be negative."), title=_("Invalid Years"))
		seen = set()
		for row in self.required_trainings:
			if row.training_program in seen:
				frappe.throw(_("Row {0}: {1} is listed more than once.").format(row.idx, frappe.bold(row.training_program)),
					title=_("Duplicate Training"))
			seen.add(row.training_program)
