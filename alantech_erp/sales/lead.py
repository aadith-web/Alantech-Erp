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

import re

import frappe
from erpnext.crm.doctype.lead.lead import Lead
from frappe import _
from frappe.utils import cstr, comma_and, escape_html, get_link_to_form, now_datetime

# Phone fields checked as mobile numbers, with the label named in the message
MOBILE_FIELDS = {"mobile_no": "Mobile No", "whatsapp_no": "WhatsApp"}
NOT_QUALIFIED = "Not Qualified"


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

	doc.mobile_search = mobile_search_text(doc.get("mobile_no"), doc.get("whatsapp_no"))


def mobile_search_text(*numbers):
	"""Digits-only copy of Mobile No / WhatsApp for the list search (Lead.mobile_search): country
	code + number, the number with its trunk 0 and the number alone, so a search finds +971-50...,
	00971... and 050... alike. Searched with the digits only (listSearch.js alt_search_digit_fields)."""
	import phonenumbers

	parts = []
	for number in numbers:
		raw = cstr(number).strip()
		if not raw:
			continue
		try:
			parsed = phonenumbers.parse(raw)
			national = phonenumbers.national_significant_number(parsed)
			parts += [f"{parsed.country_code}{national}", f"0{national}", national]
		except phonenumbers.NumberParseException:
			parts.append(re.sub(r"\D", "", raw))
	return " ".join(dict.fromkeys(p for p in parts if p))


class AlantechLead(Lead):
	"""ERPNext makes a Contact for a new Lead. A Lead with neither Mobile No nor Email ID gets none,
	so no empty Contact is left behind. The Contact is made later by on_update, once a save adds
	a Mobile No or Email ID to a Lead that has no Contact."""

	def validate(self):
		super().validate()
		self.check_mobile_no_is_unique()
		self.check_not_qualified()

	def check_not_qualified(self):
		"""Not Qualified needs a new row in the Notes table. Setting it records who and when (alt_qualified_by / alt_qualified_on)."""
		if self.status != NOT_QUALIFIED or not (self.is_new() or self.has_value_changed("status")):
			return
		saved = set(frappe.get_all("CRM Note", filters={"parent": self.name, "parentfield": "notes"}, pluck="name")) if not self.is_new() else set()
		new_notes = [row for row in self.get("notes") or [] if row.name not in saved and cstr(row.note).strip()]
		if not new_notes:
			frappe.throw(_("Add a note in the Notes tab to mark a Lead as Not Qualified"), title=_("Note Required"))
		self.alt_qualified_by = frappe.session.user
		self.alt_qualified_on = now_datetime()

	def check_mobile_no_is_unique(self):
		"""Same number in another format ("+91 98470 12345" / "09847012345") counts as the same Mobile No."""
		from alantech_erp.sales.customer_unique import mobile_key

		# New leads and changed numbers only: a save that leaves the number as it is is not blocked
		# by an older duplicate (the Yes / No prompt works the same way, see find_lead_conflicts)
		if not (self.is_new() or self.has_value_changed("mobile_no")):
			return
		key = mobile_key(self.mobile_no) if self.mobile_no else None
		if not key:
			return
		tail = re.sub(r"\D", "", key)[-8:]
		rows = frappe.get_all(
			"Lead",
			filters={"mobile_no": ["like", f"%{tail}%"], "name": ["!=", self.name]},
			fields=["name", "title", "lead_name", "mobile_no"],
			limit=100,
		)
		duplicates = [r for r in rows if mobile_key(r.mobile_no) == key][:5]
		if not duplicates:
			return
		links = [
			frappe.bold(get_link_to_form("Lead", d.name, f"{escape_html(d.title or d.lead_name or d.name)} ({d.name})"))
			for d in duplicates
		]
		frappe.throw(
			_("Mobile No must be unique, it is already used in {0}").format(comma_and(links)),
			frappe.DuplicateEntryError,
		)

	def check_email_id_is_unique(self):
		"""ERPNext's check, but the message names each lead (its title and ID) that already has the email."""
		if not (self.is_new() or self.has_value_changed("email_id")):
			return  # new leads and changed emails only, as the Mobile No check
		if not self.email_id or frappe.db.get_single_value("CRM Settings", "allow_lead_duplication_based_on_emails"):
			return
		duplicates = frappe.get_all(
			"Lead",
			filters={"email_id": self.email_id, "name": ["!=", self.name]},
			fields=["name", "title", "lead_name"],
			limit=5,
		)
		if not duplicates:
			return
		links = [
			frappe.bold(get_link_to_form("Lead", d.name, f"{escape_html(d.title or d.lead_name or d.name)} ({d.name})"))
			for d in duplicates
		]
		frappe.throw(
			_("Email Address must be unique, it is already used in {0}").format(comma_and(links)),
			frappe.DuplicateEntryError,
		)

	def create_contact(self):
		if not (cstr(self.mobile_no).strip() or cstr(self.email_id).strip()):
			return None
		return super().create_contact()


# --------------------------------------------------------------------------- Yes / No before save
def _lead_conflicts(lead, mobile_no=None, email_id=None):
	"""Other leads that already have this Mobile No / Email ID (numbers compared after cleaning up)."""
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	mkey = mobile_key(mobile_no) if mobile_no else None
	ekey = email_key(email_id) if email_id else None
	or_filters = []
	if mkey:
		tail = re.sub(r"\D", "", mkey)[-8:]
		or_filters.append(["mobile_no", "like", f"%{tail}%"])
	if ekey:
		or_filters.append(["email_id", "=", ekey])
	if not or_filters:
		return []
	rows = frappe.get_all(
		"Lead",
		or_filters=or_filters,
		filters={"name": ["!=", lead or ""]},
		fields=["name", "title", "lead_name", "mobile_no", "email_id"],
		limit=200,
	)
	found = []
	for row in rows:
		if mkey and mobile_key(row.mobile_no) == mkey:
			found.append({"field": "mobile_no", "value": mobile_no, "lead": row.name, "lead_title": row.title or row.lead_name or row.name})
		if ekey and email_key(row.email_id) == ekey:
			found.append({"field": "email_id", "value": email_id, "lead": row.name, "lead_title": row.title or row.lead_name or row.name})
	return found


@frappe.whitelist()
def find_lead_conflicts(lead=None, mobile_no=None, email_id=None):
	"""Shown as Yes / No before a lead is saved with a Mobile No / Email ID another lead has.
	A value the saved lead already has is not checked again: an older duplicate must not block
	saving a change to another field."""
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	frappe.has_permission("Lead", "read", throw=True)
	if lead:
		saved = frappe.db.get_value("Lead", lead, ["mobile_no", "email_id"], as_dict=True) or {}
		if mobile_no and mobile_key(mobile_no) == mobile_key(saved.get("mobile_no")):
			mobile_no = None
		if email_id and email_key(email_id) == email_key(saved.get("email_id")):
			email_id = None
	rows = _lead_conflicts(lead or None, mobile_no, email_id)
	for row in rows:  # leads the user may not open: no name, no link
		if not frappe.has_permission("Lead", "read", row["lead"]):
			row["lead"] = None
			row["lead_title"] = _("a lead in another team")
	return rows


@frappe.whitelist()
def release_lead_values(lead=None, mobile_no=None, email_id=None):
	"""Yes in the prompt: take the Mobile No / Email ID off the other leads (and their contacts), so this
	lead can have it. Each other lead gets another value from its contacts; if it has none, nothing
	is changed and the save is stopped with a message."""
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	frappe.has_permission("Lead", "write", throw=True)
	mkey = mobile_key(mobile_no) if mobile_no else None
	ekey = email_key(email_id) if email_id else None
	names = sorted({c["lead"] for c in _lead_conflicts(lead or None, mobile_no, email_id)})
	for name in names:  # a lead in another team is not changed from here (the save stops)
		if not frappe.has_permission("Lead", "write", name):
			frappe.throw(
				_("A lead in another team has this Mobile No / Email ID. Ask its owner to change it, then save this lead."),
				title=_("Lead In Another Team"),
			)
	plans = [_lead_release_plan(name, mkey, ekey) for name in names]
	for plan in plans:
		_apply_lead_release(plan, mkey, ekey)
	return names


def _lead_release_plan(name, mkey, ekey):
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	contact_names = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Contact", "link_doctype": "Lead", "link_name": name},
		pluck="parent",
	)
	contacts = [frappe.get_doc("Contact", c) for c in sorted(set(contact_names))]
	current = frappe.db.get_value("Lead", name, ["mobile_no", "email_id", "title", "lead_name"], as_dict=True) or {}
	plan = {"name": name, "title": current.get("title") or current.get("lead_name") or name, "contacts": contacts, "new_mobile": None, "new_email": None}

	def replacement(table, field, key_of, key):
		return next(
			(getattr(r, field) for c in contacts for r in c.get(table) or []
				if getattr(r, field) and key_of(getattr(r, field)) != key),
			None,
		)

	if mkey and mobile_key(current.get("mobile_no")) == mkey:
		plan["new_mobile"] = replacement("phone_nos", "phone", mobile_key, mkey)
		if not plan["new_mobile"]:
			frappe.throw(
				_("Lead {0} has no other Mobile No. Add a new Mobile No to it first, then save this lead.").format(
					get_link_to_form("Lead", name, plan["title"])
				),
				title=_("Cannot Move Mobile No"),
			)
	if ekey and email_key(current.get("email_id")) == ekey:
		plan["new_email"] = replacement("email_ids", "email_id", email_key, ekey)
		if not plan["new_email"]:
			frappe.throw(
				_("Lead {0} has no other Email ID. Add a new Email ID to it first, then save this lead.").format(
					get_link_to_form("Lead", name, plan["title"])
				),
				title=_("Cannot Move Email ID"),
			)
	return plan


def _apply_lead_release(plan, mkey, ekey):
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	for contact in plan["contacts"]:
		contact.set("phone_nos", [r for r in contact.phone_nos if not (mkey and mobile_key(r.phone) == mkey)])
		contact.set("email_ids", [r for r in contact.email_ids if not (ekey and email_key(r.email_id) == ekey)])
		if mkey and mobile_key(contact.mobile_no) == mkey:
			contact.mobile_no = plan["new_mobile"] or ""
		if ekey and email_key(contact.email_id) == ekey:
			contact.email_id = plan["new_email"] or ""
		contact.save(ignore_permissions=True)

	values = {}
	if plan["new_mobile"]:
		values["mobile_no"] = plan["new_mobile"]
	if plan["new_email"]:
		values["email_id"] = plan["new_email"]
	if values:
		frappe.db.set_value("Lead", plan["name"], values, update_modified=False)


def address_on_update(doc, method=None):
	"""Address Line 1 on the Lead is saved to its Address: the primary one, or the latest when none is primary.
	A Lead without an Address gets nothing here: an Address needs City and Country, which the Lead may not have yet."""
	if not doc.has_value_changed("address_line1"):
		return
	addresses = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Address", "link_doctype": "Lead", "link_name": doc.name},
		pluck="parent",
		distinct=True,
	)
	if not addresses:
		return
	primary = frappe.db.get_value(
		"Address", {"name": ["in", addresses], "is_primary_address": 1}, "name", order_by="modified desc"
	)
	name = primary or frappe.db.get_value("Address", {"name": ["in", addresses]}, "name", order_by="modified desc")
	address = frappe.get_doc("Address", name)
	address.address_line1 = cstr(doc.address_line1).strip()
	address.save(ignore_permissions=True)


# Address fields shown in the Lead's Address & Contacts block -> the Address field they come from
LEAD_ADDRESS_FIELDS = {
	"address_line1": "address_line1",
	"city": "city",
	"state": "state",
	"country": "country",
	"pincode": "pincode",
}


def address_to_lead(doc, method=None):
	"""An Address added or saved on a Lead (the + Address button) fills the Lead's Address & Contacts fields
	from the primary Address of that Lead (the latest when none is primary). Only the Address that is the
	Lead's current one is copied, so an older Address does not overwrite the fields."""
	meta = frappe.get_meta("Lead")
	for link in doc.get("links") or []:
		if link.link_doctype != "Lead" or not link.link_name:
			continue
		addresses = frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "Address", "link_doctype": "Lead", "link_name": link.link_name},
			pluck="parent",
			distinct=True,
		)
		primary = frappe.db.get_value(
			"Address", {"name": ["in", addresses], "is_primary_address": 1}, "name", order_by="modified desc"
		)
		current = primary or frappe.db.get_value("Address", {"name": ["in", addresses]}, "name", order_by="modified desc")
		if current != doc.name:
			continue
		values = {
			lead_field: doc.get(address_field)
			for lead_field, address_field in LEAD_ADDRESS_FIELDS.items()
			if meta.has_field(lead_field) and doc.get(address_field) is not None
		}
		if values:
			frappe.db.set_value("Lead", link.link_name, values, update_modified=False)


def on_update(doc, method=None):
	changed = [f for f in ("email_id", "mobile_no", "phone") if doc.has_value_changed(f)]
	if not changed:
		return
	contacts = linked_contacts(doc.name)
	if not contacts:
		# only when this save changed the values: a Contact the user unlinked is not made again
		if "email_id" in changed or "mobile_no" in changed:
			_create_contact(doc)
		return
	for name in contacts:
		contact = frappe.get_doc("Contact", name)
		if "email_id" in changed:
			_set_primary(contact, "email_ids", "email_id", doc.email_id, "is_primary")
		if "mobile_no" in changed:
			_set_primary(contact, "phone_nos", "phone", doc.mobile_no, "is_primary_mobile_no")
		if "phone" in changed:
			_set_primary(contact, "phone_nos", "phone", doc.phone, "is_primary_phone")
		contact.save(ignore_permissions=True)


def _create_contact(doc):
	contact = doc.create_contact()  # None when the Lead still has no Mobile No or Email ID
	if contact:
		contact.append("links", {"link_doctype": "Lead", "link_name": doc.name, "link_title": doc.lead_name})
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
