# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Band master (B1 to B10 in the PDF "Employee Grade, Level & Salary Band" Ver1): the Band of an
Employee Level, shown on the Employee Grade. HR may add bands. Seeded by setup/employee_grade.py."""

import re

from frappe.model.document import Document


class EmployeeBand(Document):
	def validate(self):
		self.band = (self.band or "").strip()
		if not self.sort_order:
			digits = re.search(r"\d+", self.band)
			self.sort_order = int(digits.group()) if digits else 0
