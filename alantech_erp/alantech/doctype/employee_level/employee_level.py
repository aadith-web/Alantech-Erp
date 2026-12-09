# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Level master (L1 to L10 in the PDF "Employee Grade, Level & Salary Band" Ver1) with its Band:
an Employee Grade on this Level always has this Band. HR may add levels. Seeded by
setup/employee_grade.py."""

import re

import frappe
from frappe import _
from frappe.model.document import Document

# "L11" (any case): the level's band is "B11"
NUMBERED = re.compile(r"^\s*[lL]\s*(\d+)\s*$")


class EmployeeLevel(Document):
	def validate(self):
		self.level = (self.level or "").strip()
		if not self.sort_order:
			digits = re.search(r"\d+", self.level)
			self.sort_order = int(digits.group()) if digits else 0
		self.set_numbered_band()

	def set_numbered_band(self):
		"""L<n>: Band B<n>, created when the master has no such band (the form shows the Band
		read only). Other names keep the Band HR picked, which is then required."""
		match = NUMBERED.match(self.level)
		if not match:
			if not self.band:
				frappe.throw(_("Pick a Band for Level {0}.").format(frappe.bold(self.level)), title=_("Band Required"))
			return
		band = f"B{int(match.group(1))}"
		if not frappe.db.exists("Employee Band", band):
			frappe.get_doc({"doctype": "Employee Band", "band": band}).insert(ignore_permissions=True)
		self.band = band
