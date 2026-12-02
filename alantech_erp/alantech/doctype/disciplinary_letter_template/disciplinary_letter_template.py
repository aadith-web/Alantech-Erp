# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Disciplinary Letter Template: Warning / Suspension letter text in English and Arabic, with Jinja
fields from the Disciplinary Case (ClickUp 14yr2e58rwv). Filled in by
disciplinary_case.generate_letter; the field list is on the form (fields_help)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.jinja import validate_template


class DisciplinaryLetterTemplate(Document):
	def validate(self):
		for field in ("body_en", "body_ar"):
			if self.get(field):
				try:
					validate_template(self.get(field))
				except frappe.ValidationError:
					frappe.clear_last_message()
					frappe.throw(
						_("{0} has a template error.").format(_(self.meta.get_label(field)))
						+ " "
						+ _("Check that every {{ }} and {% %} tag is complete."),
						title=_("Invalid Template"),
					)
