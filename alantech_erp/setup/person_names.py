"""Person names take letters only: First / Middle / Last Name of Employee, Lead, User and Customer,
and the Customer Name of an Individual. Company names are not restricted ("3M India", "Smith & Co.").

Letters A-Z / a-z and spaces ("Mohammed Rizwan", "V S"); no digits, symbols or accented letters.
The form does not let anything else be typed (public/js/name_letters_only.js); this is the check on
save, for the form, the API and Data Import. Hooked in hooks.py: validate.

Not checked:
- names that did not change, so an older record can still be saved;
- records made by the system (patches, scheduled jobs, and ignore_permissions: LDAP / OAuth login);
- Contact: ERPNext also makes contacts itself, e.g. named after a lead's email address.
"""

import re

import frappe
from frappe import _
from frappe.utils import escape_html

NAME_FIELDS = ("first_name", "middle_name", "last_name")


class InvalidPersonNameError(frappe.ValidationError):
	pass


def is_person_name(value):
	return bool(re.fullmatch(r"[A-Za-z ]+", value))


def entered_by_user(doc):
	# tests name their records with digits; a test of this rule sets the flag
	if frappe.flags.in_test:
		return bool(frappe.flags.alt_check_person_names)
	if frappe.flags.in_import:
		return True
	return bool(getattr(frappe.local, "request", None)) and not doc.flags.ignore_permissions


def validate_person_names(doc, method=None):
	if not entered_by_user(doc):
		return
	fields = list(NAME_FIELDS)
	if doc.doctype == "Customer" and doc.customer_type == "Individual":
		fields.append("customer_name")

	invalid = []
	for field in fields:
		value = (doc.get(field) or "").strip()
		if not value or is_person_name(value):
			continue
		changed = doc.is_new() or doc.has_value_changed(field)
		if field == "customer_name":
			changed = changed or doc.has_value_changed("customer_type")  # a company made an Individual
		if changed:
			# the value too: the import preview finds the column by it (employee_import_check.pick_field)
			message = _("{0} can contain only letters (A-Z, a-z) and spaces. Numbers and symbols are not allowed.")
			label = f"{_(doc.meta.get_label(field))} ({escape_html(value)})"
			invalid.append(message.format(frappe.bold(label)))
	if invalid:
		frappe.throw("<br>".join(invalid), InvalidPersonNameError, title=_("Invalid Name"))
