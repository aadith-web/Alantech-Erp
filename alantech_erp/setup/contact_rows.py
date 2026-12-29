# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Contact: emails and numbers in one table (Email ID, Contact Number, Is Primary).

Frappe and ERPNext read the two standard tables, Email IDs and Contact Numbers (emails, quotations, customers,
leads, the duplicate check). They stay the stored data and are only hidden. The one table is the form's view:

  onload           fills it from the two tables
  to_standard      before_validate: writes it back to them, then empties it, so nothing is stored twice

A Contact saved without it (made from a Lead or a User, API, import) keeps using the two tables as before.
The first row needs both the email and the number; every other row needs one of them (check_rows, contact.js).
alt_row on both tables remembers which email and number were on one line.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils import cint, cstr

FIELD = "alt_contact_rows"
ROW = "alt_row"
STANDARD = ("email_ids", "phone_nos")


def execute():
	"""after_migrate"""
	row_no = {"fieldname": ROW, "label": "Line", "fieldtype": "Int", "hidden": 1, "read_only": 1, "print_hide": 1}
	fields = {
		"Contact": [
			{
				"fieldname": FIELD,
				"label": "Email and Contact Number",
				"fieldtype": "Table",
				"options": "Contact Email Number",
				"insert_after": "phone_nos",
				"mandatory_depends_on": "eval:1",
				"print_hide": 1,
			}
		],
		"Contact Email": [{**row_no, "insert_after": "is_primary"}],
		"Contact Phone": [{**row_no, "insert_after": "is_primary_mobile_no"}],
	}
	missing = {
		doctype: rows
		for doctype, rows in fields.items()
		if not frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": rows[0]["fieldname"]})
	}
	if missing:
		create_custom_fields(missing, ignore_validate=True)
	if "Contact" in missing:
		# required is checked on the one table and in setup/contact_mandatory.py
		for table in STANDARD:
			for prop, value in (("reqd", "0"), ("hidden", "1")):
				make_property_setter("Contact", table, prop, value, "Check", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Contact")


# --------------------------------------------------------------------------- two tables -> one
def onload(doc, method=None):
	if not doc.meta.has_field(FIELD):
		return
	doc.set(FIELD, [])
	for row in lines(doc):
		doc.append(FIELD, {"name": frappe.generate_hash(length=10), **row})


def lines(doc):
	"""[{email_id, phone, is_primary, email_row, phone_row}]"""
	emails = sorted(doc.get("email_ids") or [], key=lambda r: not r.is_primary)
	phones = sorted(doc.get("phone_nos") or [], key=lambda r: (not r.is_primary_mobile_no, not r.is_primary_phone))
	placed = {}  # line number -> [email row, phone row]
	left = []
	for side, rows in enumerate((emails, phones)):
		for row in rows:
			line = cint(row.get(ROW))
			if line and not placed.setdefault(line, [None, None])[side]:
				placed[line][side] = row
			else:
				left.append((side, row))
	result = [placed[line] for line in sorted(placed)]
	for side, row in left:  # not from the form: beside the first value that has none
		free = next((pair for pair in result if not pair[side]), None)
		if not free:
			free = [None, None]
			result.append(free)
		free[side] = row

	email = next((pair for pair in result if pair[0] and pair[0].is_primary), None)
	mobile = next((pair for pair in result if pair[1] and pair[1].is_primary_mobile_no), None)
	primary = email if email and (not mobile or not email[1]) else mobile
	return [
		{
			"email_id": pair[0].email_id if pair[0] else None,
			"phone": pair[1].phone if pair[1] else None,
			"is_primary": int(pair is primary),
			"email_row": pair[0].name if pair[0] else None,
			"phone_row": pair[1].name if pair[1] else None,
		}
		for pair in result
	]


# --------------------------------------------------------------------------- one table -> two
def check_rows(doc):
	"""First row: Email ID and Contact Number. Other rows: at least one of them."""
	problems = []
	for idx, row in enumerate(doc.get(FIELD) or [], 1):
		email, phone = cstr(row.email_id).strip(), cstr(row.phone).strip()
		if idx == 1:
			missing = [label for label, value in ((_("Email ID"), email), (_("Contact Number"), phone)) if not value]
			if missing:
				problems.append(_("Row 1: enter {0}.").format(frappe.bold((" " + _("and") + " ").join(missing))))
		elif not email and not phone:
			problems.append(_("Row {0}: enter an Email ID or a Contact Number, or delete the row.").format(idx))
	if problems:
		frappe.throw("<br>".join(problems), frappe.MandatoryError, title=_("Email and Contact Number Required"))


def to_standard(doc):
	rows = doc.get(FIELD)
	if not rows:
		return
	for row in rows:
		row.email_id, row.phone = cstr(row.email_id).strip(), cstr(row.phone).strip()
	rows = [row for row in rows if row.email_id or row.phone]
	ticked = [row for row in rows if row.is_primary]
	if len(ticked) > 1:
		frappe.throw(_("Only one row can be Is Primary in {0}.").format(frappe.bold(_("Email and Contact Number"))))
	first = ticked or rows[:1]
	main_email = next((row for row in first + rows if row.email_id), None)
	main_phone = next((row for row in first + rows if row.phone), None)

	emails = _rows(doc, "email_ids", rows, "email_id", "email_row")
	for source, row in emails:
		row.is_primary = int(source is main_email)

	# Mobile No is the primary row's number. Phone (a Lead's landline) stays on its own number; it moves along
	# only when it was the same number as Mobile No, or when no number was marked at all
	before = doc.get("phone_nos") or []
	together = not any(row.is_primary_phone or row.is_primary_mobile_no for row in before) or any(
		row.is_primary_phone and row.is_primary_mobile_no for row in before
	)
	phones = _rows(doc, "phone_nos", rows, "phone", "phone_row")
	for source, row in phones:
		row.is_primary_mobile_no = int(source is main_phone)
		if together:
			row.is_primary_phone = row.is_primary_mobile_no

	doc.set("email_ids", [row for _source, row in emails])
	doc.set("phone_nos", [row for _source, row in phones])
	for table in STANDARD:
		for idx, row in enumerate(doc.get(table), 1):
			row.idx = idx
	doc.set(FIELD, [])


def _rows(doc, table, rows, field, ref):
	"""(row of the one table, its row in `table`): the stored row it came from, else a new one."""
	stored = {row.name: row for row in doc.get(table) or [] if row.name}
	result = []
	for line, source in enumerate(rows, 1):
		if not source.get(field):
			continue
		row = stored.pop(source.get(ref), None) or doc.append(table, {})
		row.set(field, source.get(field))
		row.set(ROW, line)
		result.append((source, row))
	return result
