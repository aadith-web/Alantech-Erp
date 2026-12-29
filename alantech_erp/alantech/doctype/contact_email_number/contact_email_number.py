# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
from frappe.model.document import Document


class ContactEmailNumber(Document):
	"""A row of the Contact form's one table for emails and numbers. Never stored: see setup/contact_rows.py."""
