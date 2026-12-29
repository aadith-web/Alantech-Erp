# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Contact: First Name, an email and a phone number are mandatory.

Email Address, Phone and Mobile No on a Contact are read only: they come from the Email IDs and
Contact Numbers tables. The form shows these two as one table (setup/contact_rows.py), so they are
checked here (at least one row each) and not by a "required" mark on a hidden field.

Mandatory for whoever saves a Contact (form, API). Not for a Contact that Frappe / ERPNext makes on
the side, e.g. for a new User, a Lead with only an email or a request for quotation: these often
have no phone, and the User or Lead itself could not be saved (before_validate).

Phone and Mobile No are filled from the row ticked as primary only. When no row is ticked the first
number is used for both, so a number that was entered always shows on the Contact.

execute() runs after every migrate; a property changed on the site (Customize Form) is kept.
"""

import frappe
from frappe import _
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from alantech_erp.setup.contact_rows import check_rows, to_standard
from alantech_erp.setup.saved_by_user import saved_by_user

MANDATORY = ("first_name",)
TABLES = {"email_ids": "Email ID", "phone_nos": "Contact Number"}


def execute():
	for fieldname in MANDATORY:
		if not frappe.db.exists("Property Setter", {"doc_type": "Contact", "field_name": fieldname, "property": "reqd"}):
			make_property_setter("Contact", fieldname, "reqd", "1", "Check", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Contact")


def before_validate(doc, method=None):
	"""Contact before_validate (hooks.py)."""
	by_user = saved_by_user("Contact")
	if by_user and not doc.flags.ignore_mandatory:
		check_rows(doc)
	to_standard(doc)
	if not by_user:
		doc.flags.ignore_mandatory = True  # made in the background
		return
	missing = [_(label) for table, label in TABLES.items() if not doc.get(table)]
	if missing and not doc.flags.ignore_mandatory:
		frappe.throw(
			_("Enter {0} of the contact.").format(frappe.bold((" " + _("and") + " ").join(missing))),
			frappe.MandatoryError,
			title=_("Email and Contact Number Required"),
		)
	numbers = [row for row in doc.get("phone_nos") or [] if row.phone]
	if numbers and not any(row.is_primary_phone or row.is_primary_mobile_no for row in numbers):
		numbers[0].is_primary_phone = numbers[0].is_primary_mobile_no = 1
