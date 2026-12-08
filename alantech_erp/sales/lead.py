"""Lead edits reach the Lead's Contact.

ERPNext makes the Contact (with the Lead's email, phone and mobile) only when the Lead is created,
so a later change to Email ID or Mobile No on the Lead never reached it. This copies the changed
values to the primary rows of every Contact linked to the Lead. A Contact saved here then passes on
to its customers (sales/customer_unique.py contact_on_update).

Mobile No and WhatsApp are Phone fields with a country code picker (setup/sales_flow.py), checked
like the Employee's Mobile: a mobile number of the chosen country, saved as +91-9876543210.

Lead (doc_events)
  validate   Mobile No / WhatsApp: country code and mobile number (new leads and changed numbers)
  on_update  Email ID / Mobile No / Phone changed -> the linked Contact's primary row
"""

import frappe
from frappe import _
from frappe.utils import cstr

# Phone fields checked as mobile numbers, with the label named in the message
MOBILE_FIELDS = {"mobile_no": "Mobile No", "whatsapp_no": "WhatsApp"}


def validate(doc, method=None):
	"""Mobile No / WhatsApp: a mobile number of the selected country, as on the Employee.
	New leads and changed numbers only: older numbers saved without a country code stay until edited."""
	from alantech_erp.setup.employee_validation import (
		check_mobile_number,
		format_mobile_number,
		import_mobile_error,
		restore_plus_sign,
	)

	for field, label in MOBILE_FIELDS.items():
		value = doc.get(field)
		if not value or not (doc.is_new() or doc.has_value_changed(field)):
			continue
		error = None
		if frappe.flags.in_import:
			value = restore_plus_sign(value)  # "+" dropped by the spreadsheet
			error = import_mobile_error(value)
		error = error or check_mobile_number(value, label)
		if error:
			frappe.throw(error, frappe.InvalidPhoneNumberError, title=_("Invalid {0}").format(_(label)))
		doc.set(field, format_mobile_number(value))


def on_update(doc, method=None):
	changed = [f for f in ("email_id", "mobile_no", "phone") if doc.has_value_changed(f)]
	if not changed:
		return
	for name in linked_contacts(doc.name):
		contact = frappe.get_doc("Contact", name)
		if "email_id" in changed:
			_set_primary(contact, "email_ids", "email_id", doc.email_id, "is_primary")
		if "mobile_no" in changed:
			_set_primary(contact, "phone_nos", "phone", doc.mobile_no, "is_primary_mobile_no")
		if "phone" in changed:
			_set_primary(contact, "phone_nos", "phone", doc.phone, "is_primary_phone")
		contact.save(ignore_permissions=True)


def linked_contacts(lead_name):
	return frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Contact", "link_doctype": "Lead", "link_name": lead_name},
		pluck="parent",
		distinct=True,
	)


def _set_primary(contact, table, field, value, flag):
	"""Set the value of the row flagged as primary; add one if there is none, remove it if emptied."""
	value = cstr(value).strip()
	row = next((r for r in contact.get(table) or [] if r.get(flag)), None)
	if not value:
		if row:
			contact.remove(row)
		return
	if row:
		row.set(field, value)
	else:
		contact.append(table, {field: value, flag: 1})
