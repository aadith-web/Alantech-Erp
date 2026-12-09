"""Aadhaar / PAN number kept the same on the Employee and on the employee's documents.

ClickUp: https://app.clickup.com/t/14yr2e57r7k (Aadhaar / PAN Number on Employee) with the
Employee Documents (HR-F07). A document type is matched by its Number Format, not its name:
Aadhaar -> Employee.alt_aadhaar_number, PAN -> Employee.pan_number, Emirates ID ->
Employee.alt_emirates_id (ClickUp https://app.clickup.com/t/14yr2e5945a), Passport / Indian
Passport -> Employee.passport_number, with the passport's Date of Issue, Valid Up To and Place of
Issue (Personal tab) kept equal to the document's Issue Date, Expiry Date and Place of Issue.

- New document: a blank number is filled from the Employee (the form fills it as soon as the
  Document Type is chosen, get_employee_number; the server again on save, fill_from_employee).
- Document saved and Approved (HR uploads are approved at once, an employee's upload once HR
  approves it): its number is copied to the Employee (update_employee, Document.on_update): only
  that field, after the Employee's own checks (format, Aadhaar unique), with a timeline note. A
  full Employee save would re-run role profiles, approvers etc. and the Aadhaar + PAN pair rule.
- Employee saved with a changed Aadhaar / PAN: the employee's documents of that format, except
  rejected ones, get the new number (update_documents, Employee.on_update).
The Employee is not saved, so its on_update does not run back to the documents.
Both sides check numbers with document_number.clean_number, so they accept the same numbers.
"""

import frappe
from frappe import _
from frappe.utils import getdate, today

from alantech_erp.alantech.doctype.document.document_number import get_rules, number_key

EMPLOYEE_FIELDS = {
	"Aadhaar": "alt_aadhaar_number",
	"PAN": "pan_number",
	"Emirates ID": "alt_emirates_id",
	"Passport": "passport_number",
	"Indian Passport": "passport_number",
}
PASSPORT_FIELD = "passport_number"
# Passport document field -> Employee field (Personal tab), copied with the number
PASSPORT_DETAILS = {"issue_date": "date_of_issue", "expiry_date": "valid_upto", "place_of_issue": "place_of_issue"}


def details_for(field):
	"""Other document fields kept equal to the Employee with this number field."""
	return PASSPORT_DETAILS if field == PASSPORT_FIELD else {}
REJECTED = "Rejected"
APPROVED = "Approved"


def employee_field(document_type):
	"""Employee field holding this document type's number, or None."""
	if not document_type:
		return None
	return EMPLOYEE_FIELDS.get(get_rules(document_type).get("number_format"))


def employee_value(number):
	"""The number as compared on both sides: compact, upper case (Aadhaar 234567890124)."""
	return number_key(number) or None


def employee_display(field, value):
	"""How the Employee stores it: Aadhaar in groups of four ("2345 6789 0124"), Emirates ID
	hyphenated ("784-1990-1234567-6"), PAN as is."""
	from alantech_erp.setup.employee_nationality import format_identity_number

	return format_identity_number(field, value)


@frappe.whitelist()
def get_employee_number(employee: str, document_type: str):
	"""Document form: the number saved on the Employee for this document type."""
	field = employee_field(document_type)
	if not field or not employee:
		return None
	frappe.has_permission("Employee", "read", employee, throw=True)
	return frappe.db.get_value("Employee", employee, field)


@frappe.whitelist()
def get_employee_values(employee: str, document_type: str) -> dict:
	"""Document form: {card_number, and for a passport issue_date, expiry_date, place_of_issue}
	as saved on the Employee."""
	field = employee_field(document_type)
	if not field or not employee:
		return {}
	frappe.has_permission("Employee", "read", employee, throw=True)
	details = details_for(field)
	values = frappe.db.get_value("Employee", employee, [field, *details.values()], as_dict=True) or {}
	out = {"card_number": values.get(field)}
	out.update({doc_field: values.get(emp_field) for doc_field, emp_field in details.items()})
	return {k: v for k, v in out.items() if v}


def fill_from_employee(doc):
	"""Document.validate (new documents): blank number (and passport dates / place) = the Employee's."""
	if not doc.is_new() or doc.reference_doctype != "Employee" or not doc.reference_name:
		return
	field = employee_field(doc.document_type)
	if not field:
		return
	if not (doc.card_number or "").strip():
		doc.card_number = frappe.db.get_value("Employee", doc.reference_name, field)
	for doc_field, emp_field in details_for(field).items():
		if not doc.get(doc_field):
			value = frappe.db.get_value("Employee", doc.reference_name, emp_field)
			# an expired passport's date is not copied: a new document cannot expire in the past
			if value and not (doc_field == "expiry_date" and getdate(value) < getdate(today())):
				doc.set(doc_field, value)


def update_employee(doc):
	"""Document.on_update: an approved Aadhaar / PAN document sets the Employee's number."""
	if doc.flags.alt_from_employee or doc.reference_doctype != "Employee" or doc.approval_status != APPROVED:
		return
	field = employee_field(doc.document_type)
	value = employee_value(doc.card_number)
	if not field or not value or not doc.reference_name:
		return
	details = details_for(field)
	current = frappe.db.get_value("Employee", doc.reference_name, [field, "alt_nationality", *details.values()], as_dict=True)
	updates = {}
	if employee_value(current.get(field)) != value:
		from alantech_erp.setup.employee_nationality import check_identity_number, check_passport_number

		# only these fields: a full Employee save would also re-run role profiles, approvers etc.
		if field == PASSPORT_FIELD:
			updates[field] = check_passport_number(value, current.alt_nationality, doc.reference_name)
		else:
			check_identity_number(field, value, doc.reference_name)
			updates[field] = employee_display(field, value)
	for doc_field, emp_field in details.items():
		if doc.get(doc_field) and str(doc.get(doc_field)) != str(current.get(emp_field) or ""):
			updates[emp_field] = doc.get(doc_field)
	if not updates:
		return
	frappe.db.set_value("Employee", doc.reference_name, dict(updates))  # set_value adds modified / modified_by to the dict
	meta = frappe.get_meta("Employee")
	changes = ", ".join(_("{0} set to {1}").format(_(meta.get_label(f)), frappe.format(v, meta.get_field(f))) for f, v in updates.items())
	frappe.get_doc("Employee", doc.reference_name).add_comment(
		"Info",
		_("{0} from Document {1}.").format(changes, doc.name),
	)


def update_documents(employee, method=None):
	"""Employee.on_update: a changed Aadhaar / PAN goes to the employee's documents of that format."""
	for fmt, field in EMPLOYEE_FIELDS.items():
		value = employee_value(employee.get(field))
		details = details_for(field)
		if not value or not any(employee.has_value_changed(f) for f in (field, *details.values())):
			continue
		types = frappe.get_all("Document Type Master", filters={"number_format": fmt}, pluck="name")
		for name in frappe.get_all(
			"Document",
			filters={
				"reference_doctype": "Employee",
				"reference_name": employee.name,
				"document_type": ["in", types or [""]],
				"approval_status": ["!=", REJECTED],
			},
			pluck="name",
		):
			doc = frappe.get_doc("Document", name)
			changed = number_key(doc.card_number) != value
			doc.card_number = value  # stored the document's way (e.g. "2345 6789 0124") by its validate
			for doc_field, emp_field in details.items():
				new = employee.get(emp_field)
				# a past Valid Up To is not copied: a document's Expiry Date cannot be set in the past
				if not new or str(new) == str(doc.get(doc_field) or ""):
					continue
				if doc_field == "expiry_date" and getdate(new) < getdate(today()):
					continue
				doc.set(doc_field, new)
				changed = True
			if not changed:
				continue
			doc.flags.alt_from_employee = True
			doc.save(ignore_permissions=True)
