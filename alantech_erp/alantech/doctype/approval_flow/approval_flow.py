# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class ApprovalFlow(Document):
	def validate(self):
		seen = set()
		for row in self.steps:
			if row.band_to and row.band_to <= row.band_from:
				frappe.throw(
					_("Row {0}: Up To must be above Above, or 0 for no limit.").format(row.idx),
					title=_("Invalid Band"),
				)
			key = (row.step_no, row.band_from, row.band_to)
			if key in seen:
				frappe.throw(_("Row {0} repeats a step of the same band.").format(row.idx), title=_("Duplicate Step"))
			seen.add(key)
