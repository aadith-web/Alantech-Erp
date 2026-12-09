# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Category master (e.g. "Junior Executive / Junior Engineer"): the category of an
Employee Grade (Level & Band), picked from this list instead of typed. Seeded with the ten
categories of the PDF "Employee Grade, Level & Salary Band" Ver1 (setup/employee_grade.py)."""

from frappe.model.document import Document


class EmployeeCategory(Document):
	def validate(self):
		self.employee_category = (self.employee_category or "").strip()
