import frappe
from frappe.model.document import Document


class LeadEnquiry(Document):
	def validate(self):
		self.email = (self.email or "").strip().lower()
		for field in ("company_name", "first_name", "last_name", "country"):
			if self.get(field):
				self.set(field, self.get(field).strip())
