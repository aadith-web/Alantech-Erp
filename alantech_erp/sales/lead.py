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
             Address Line 1, City and Country filled -> the Lead's Address (address_on_update)
"""

import re

import frappe
from erpnext.crm.doctype.lead.lead import Lead
from frappe import _
from frappe.model import no_value_fields, numeric_fieldtypes
from frappe.utils import cstr, comma_and, escape_html, flt, now_datetime

from alantech_erp.sales.customer_unique import check_lead_is_not_a_customer
from alantech_erp.setup.change_log import StatusTrail

# Phone fields checked as mobile numbers, with the label named in the message
MOBILE_FIELDS = {"mobile_no": "Mobile No", "whatsapp_no": "WhatsApp"}
NOT_QUALIFIED = "Not Qualified"
CONVERTED = "Converted"
# status -> (ERPNext's check that the document exists, what to do instead)
SET_BY_DOCUMENT = {
	"Opportunity": ("has_opportunity", "It is set when a Deal is created for this Lead."),
	"Quotation": ("has_quotation", "It is set when a Quotation is created for this Lead."),
	"Lost Quotation": ("has_lost_quotation", "It is set when a Quotation of this Lead is lost."),
	"Converted": ("has_customer", "It is set when a Customer is created from this Lead: use the Create Customer button."),
}
# Nobody picks these: a new Lead is Open, and Inactive comes from the daily check (sales/lead_inactivity.py)
NOT_SELECTABLE = {
	"Lead": "Select the status of the follow-up, for example Open.",
	NOT_QUALIFIED: "Use Junk Lead or Do Not Contact for a Lead that is not followed up.",
	"Inactive": "It is set by the system when a Lead has no tasks or activities for the days in CRM Settings.",
}


@frappe.whitelist()
def delete_all_linked_docs(
	docs: str | list | None = None, root_doctype: str | None = None, root_name: str | None = None
) -> dict | None:
	"""Frappe's "Delete All" (the record and everything linked to it), but not for a Lead that became business:
	Administrator would delete its Customer, and what is linked to that, with it. Its own Contact, Address and
	activities still go with the Lead."""
	from frappe.desk.form import linked_with

	if root_doctype == "Lead" and root_name:
		made = [
			f"{_(doctype)} {frappe.bold(escape_html(name))}"
			for doctype, filters in (
				("Customer", {"lead_name": root_name}),
				("Opportunity", {"opportunity_from": "Lead", "party_name": root_name}),
				("Quotation", {"quotation_to": "Lead", "party_name": root_name}),
			)
			for name in frappe.get_all(doctype, filters=filters, pluck="name", limit=5)
		]
		if made:
			frappe.throw(
				_("Lead {0} cannot be deleted. These were made from it: {1}.").format(
					frappe.bold(escape_html(root_name)), ", ".join(made)
				),
				title=_("Lead In Use"),
			)
	return linked_with.delete_all_linked_docs(docs=docs, root_doctype=root_doctype, root_name=root_name)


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


class AlantechLead(StatusTrail, Lead):
	"""ERPNext makes a Contact for a new Lead. A Lead with neither Mobile No nor Email ID gets none,
	so no empty Contact is left behind. The Contact is made later by on_update, once a save adds
	a Mobile No or Email ID to a Lead that has no Contact."""

	def validate(self):
		self.check_converted_is_read_only()
		self.check_status_by_hand()  # first: ERPNext would quietly turn the first three into Open
		super().validate()
		self.check_mobile_no_is_unique()
		check_lead_is_not_a_customer(self)
		self.check_not_qualified()

	def check_converted_is_read_only(self):
		"""A Converted Lead stays as it was: changes go to its Customer. Notes and activities can still be added.
		What the system itself saves (ignore_permissions) and Data Import are not stopped. Deleting the Customer
		sets the Lead back to Interested (ERPNext), so it can be edited again."""
		before = self.get_doc_before_save()
		if not before or before.status != CONVERTED or self.flags.ignore_permissions:
			return
		if frappe.flags.in_import or frappe.flags.in_patch or frappe.flags.in_migrate or frappe.flags.zoho_import:
			return
		changed = [df.label or df.fieldname for df in self.meta.fields if _is_changed(df, before, self)]
		if not changed:
			return
		customer = frappe.db.get_value("Customer", {"lead_name": self.name})
		where = _("Make the change in Customer {0}.").format(frappe.bold(escape_html(customer))) if customer else ""
		frappe.throw(
			_("This Lead is converted, so it cannot be changed: {0}.").format(comma_and([_(c) for c in changed], add_quotes=False))
			+ " " + where,
			title=_("Lead Converted"),
		)

	def check_status_by_hand(self):
		"""Deal, Quotation, Lost Quotation and Converted follow the document they are named after: ERPNext sets
		them when it is made. Nobody picks them. A Lead that has one already can still be saved, and old
		records may be imported with it. Lead, Not Qualified and Inactive are not picked either (NOT_SELECTABLE)."""
		if frappe.flags.in_import or frappe.flags.zoho_import:
			return
		if self.is_new() and self.status == "Lead":  # ERPNext's own default, from code that names no other
			self.status = "Open"
		if self.status in NOT_SELECTABLE and (self.is_new() or self.has_value_changed("status")):
			frappe.throw(
				_("Status {0} cannot be selected. {1}").format(
					frappe.bold(_(self.status, context="Lead")), _(NOT_SELECTABLE[self.status])
				),
				title=_("Status Not Available"),
			)
		if self.status not in SET_BY_DOCUMENT:
			return
		if not self.is_new() and not self.has_value_changed("status"):
			return
		check, message = SET_BY_DOCUMENT[self.status]
		if self.is_new() or not getattr(self, check)():
			frappe.throw(
				_("Status {0} cannot be selected. {1}").format(frappe.bold(_(self.status, context="Lead")), _(message)),
				title=_("Status Set Automatically"),
			)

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
		from alantech_erp.sales.customer_unique import mobile_key, new_tab_link

		# New leads and changed numbers only: a save that leaves the number as it is is not blocked
		# by an older duplicate (the check before save works the same way, see find_lead_conflicts)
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
		duplicates = _without_customers([r for r in rows if mobile_key(r.mobile_no) == key])[:5]
		if not duplicates:
			return
		links = [
			frappe.bold(new_tab_link("Lead", d.name, f"{escape_html(d.title or d.lead_name or d.name)} ({d.name})"))
			for d in duplicates
		]
		frappe.throw(
			_("Mobile No must be unique, it is already used in {0}").format(comma_and(links)),
			frappe.DuplicateEntryError,
		)

	def check_email_id_is_unique(self):
		"""ERPNext's check, but the message names each lead (its title and ID) that already has the email."""
		from alantech_erp.sales.customer_unique import new_tab_link

		if not (self.is_new() or self.has_value_changed("email_id")):
			return  # new leads and changed emails only, as the Mobile No check
		if not self.email_id or frappe.db.get_single_value("CRM Settings", "allow_lead_duplication_based_on_emails"):
			return
		duplicates = frappe.get_all(
			"Lead",
			filters={"email_id": self.email_id, "name": ["!=", self.name]},
			fields=["name", "title", "lead_name"],
			limit=100,
		)
		duplicates = _without_customers(duplicates)[:5]
		if not duplicates:
			return
		links = [
			frappe.bold(new_tab_link("Lead", d.name, f"{escape_html(d.title or d.lead_name or d.name)} ({d.name})"))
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


def _is_changed(df, before, now):
	if df.fieldtype in no_value_fields:  # layout, buttons and tables (Notes)
		return False
	old, new = before.get(df.fieldname), now.get(df.fieldname)
	if df.fieldtype in numeric_fieldtypes:
		return flt(old) != flt(new)
	return cstr(old) != cstr(new)


def _without_customers(leads):
	"""The leads that did not become a customer. The others are found as the customer they are now (its mobile, email and
	name are theirs too, customer_to_lead), so the message names the customer only."""
	if not leads:
		return []
	made = set(frappe.get_all("Customer", filters={"lead_name": ["in", [row.name for row in leads]]}, pluck="lead_name"))
	return [row for row in leads if row.name not in made]


# --------------------------------------------------------------------------- customer -> its lead
def customer_on_update(doc, method=None):
	"""Customer: a changed Mobile No, Email ID or (company) name goes to the Lead it was made from."""
	before = doc.get_doc_before_save()
	if before and doc.get("lead_name"):
		customer_to_lead(doc, [f for f in ("mobile_no", "email_id", "customer_name") if cstr(before.get(f)) != cstr(doc.get(f))])


def customer_after_rename(doc, method=None, old=None, new=None, merge=False):
	"""The Rename dialog changes the name too when customers are named after it."""
	if not merge and doc.get("lead_name") and frappe.defaults.get_global_default("cust_master_name") == "Customer Name":
		customer_to_lead(doc, ["customer_name"])


def customer_to_lead(customer, changed):
	"""Written past the Lead's own save, which keeps a Converted Lead as it was; its Recent Changes show who did it.
	An emptied value stays on the Lead. The name of an Individual is the person's, not a company: it is not copied."""
	from alantech_erp.sales.customer import is_individual
	from alantech_erp.setup.change_log import log

	if not changed:
		return
	fields = ["mobile_no", "email_id", "company_name", "title", "whatsapp_no"]
	lead = frappe.db.get_value("Lead", customer.lead_name, fields, as_dict=True)
	if not lead:
		return
	values = {f: customer.get(f) for f in ("mobile_no", "email_id") if f in changed and customer.get(f)}
	if "customer_name" in changed and customer.get("customer_name") and not is_individual(customer):
		values["company_name"] = values["title"] = customer.customer_name  # title as Lead.set_title
	values = {f: v for f, v in values.items() if cstr(lead.get(f)) != cstr(v)}
	if not values:
		return
	search = {"mobile_search": mobile_search_text(values["mobile_no"], lead.whatsapp_no)} if "mobile_no" in values else {}
	frappe.db.set_value("Lead", customer.lead_name, {**values, **search}, update_modified=False)
	log("Lead", customer.lead_name, {f: (lead.get(f), v) for f, v in values.items() if f != "title"}, via=("Customer", customer.name))


# --------------------------------------------------------------------------- check before save (lead.js)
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
	for row in _without_customers(rows):
		if mkey and mobile_key(row.mobile_no) == mkey:
			found.append({"field": "mobile_no", "value": mobile_no, "lead": row.name, "lead_title": row.title or row.lead_name or row.name})
		if ekey and email_key(row.email_id) == ekey:
			found.append({"field": "email_id", "value": email_id, "lead": row.name, "lead_title": row.title or row.lead_name or row.name})
	return found


@frappe.whitelist()
def find_lead_conflicts(lead=None, mobile_no=None, email_id=None, company_name=None):
	"""Shown before a lead is saved with a Mobile No / Email ID another lead or a customer has, or the company name of a
	customer, with a link to it.
	A value the saved lead already has is not checked again: an older duplicate must not block
	saving a change to another field."""
	from alantech_erp.sales.customer_unique import customers_of_lead_values, email_key, made_from_lead, mobile_key

	frappe.has_permission("Lead", "read", throw=True)
	if lead:
		saved = frappe.db.get_value("Lead", lead, ["mobile_no", "email_id", "company_name"], as_dict=True) or {}
		if cstr(company_name).strip() == cstr(saved.get("company_name")).strip():
			company_name = None
		if mobile_no and mobile_key(mobile_no) == mobile_key(saved.get("mobile_no")):
			mobile_no = None
		if email_id and email_key(email_id) == email_key(saved.get("email_id")):
			email_id = None
	customers = [
		{"field": field, "value": value, "customer": name, "customer_name": customer_name, "disabled": disabled}
		for _label, value, name, customer_name, disabled, field in customers_of_lead_values(
			mobile_no, email_id, company_name, exclude=made_from_lead(lead)
		)
	]
	for row in customers:  # another team's: no name, no link
		if not frappe.has_permission("Customer", "read", row["customer"]):
			row.update({"customer": None, "customer_name": _("a customer in another team")})
	if frappe.db.get_single_value("CRM Settings", "allow_lead_duplication_based_on_emails"):
		email_id = None  # as check_email_id_is_unique
	rows = _lead_conflicts(lead or None, mobile_no, email_id)
	for row in rows:  # leads the user may not open: no name, no link
		if not frappe.has_permission("Lead", "read", row["lead"]):
			row["lead"] = None
			row["lead_title"] = _("a lead in another team")
	return customers + rows


# Address fields shown in the Lead's Address & Contacts block -> the Address field they come from
LEAD_ADDRESS_FIELDS = {
	"address_line1": "address_line1",
	"city": "city",
	"state": "state",
	"country": "country",
	"pincode": "pincode",
}


# an Address cannot be saved without these
ADDRESS_NEEDS = ("address_line1", "city", "country")


def address_on_update(doc, method=None):
	"""The Lead's Address & Contacts fields reach its Address. With Address Line 1, City and Country filled, a Lead
	without an Address gets one; otherwise the changed fields go to its primary Address, or the latest when
	none is primary. A field emptied on the Lead stays on the Address when the Address needs it.
	An Address that cannot be saved (e.g. a State that GST does not know) is reported and never stops the Lead."""
	fields = {
		lead_field: address_field
		for lead_field, address_field in LEAD_ADDRESS_FIELDS.items()
		if doc.meta.has_field(lead_field)
	}
	if not all(f in fields for f in ADDRESS_NEEDS):
		return
	changed = [f for f in fields if doc.has_value_changed(f)]
	missing = [f for f in ADDRESS_NEEDS if not cstr(doc.get(f)).strip()]

	name = _current_address(doc.name)
	if name:
		values = {
			fields[f]: cstr(doc.get(f)).strip()
			for f in changed
			if cstr(doc.get(f)).strip() or f not in ADDRESS_NEEDS
		}
		if values:
			address = frappe.get_doc("Address", name)
			address.update(values)
			_set_gst_category(address)
			_save_address(address)
	elif not missing:
		# a deleted Address comes back only when the address fields are edited again
		if changed or not _address_was_deleted(doc):
			_save_address(_new_address(doc, fields))
	elif "address_line1" in changed and "address_line1" not in missing:
		labels = [frappe.bold(_(doc.meta.get_label(f))) for f in missing]
		frappe.msgprint(
			_("Fill {0} too, and the address is created.").format(comma_and(labels, add_quotes=False)),
			alert=True,
			indicator="orange",
		)


def _new_address(doc, fields):
	address = frappe.new_doc("Address")
	address.update({address_field: cstr(doc.get(f)).strip() for f, address_field in fields.items()})
	address.update(
		{
			"address_title": doc.company_name or doc.lead_name or doc.name,
			"address_type": "Billing",
			"is_primary_address": 1,
			"is_shipping_address": 1,
		}
	)
	address.append("links", {"link_doctype": "Lead", "link_name": doc.name, "link_title": doc.title or doc.lead_name})
	_set_gst_category(address)
	return address


def _set_gst_category(address):
	"""India Compliance refuses an Address outside India whose GST Category is not Overseas."""
	from alantech_erp.sales.customer import INDIA, OVERSEAS_CATEGORY, UNREGISTERED_CATEGORY

	if not address.meta.has_field("gst_category"):
		return
	if address.country != INDIA:
		address.gst_category = OVERSEAS_CATEGORY
		address.gstin = None
	elif address.gst_category == OVERSEAS_CATEGORY:  # the country was corrected to India
		address.gst_category = UNREGISTERED_CATEGORY


def _save_address(address):
	messages = len(frappe.local.message_log)
	frappe.db.savepoint("lead_address")
	try:
		address.save(ignore_permissions=True)
		frappe.db.release_savepoint("lead_address")
	except frappe.ValidationError as e:
		frappe.db.rollback(save_point="lead_address")
		del frappe.local.message_log[messages:]
		frappe.msgprint(
			_("The Lead is saved, but its address is not: {0}").format(cstr(e)),
			title=_("Address Not Saved"),
			indicator="orange",
		)


def _current_address(lead):
	"""The primary Address of the Lead, or the latest when none is primary."""
	addresses = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": "Address", "link_doctype": "Lead", "link_name": lead},
		pluck="parent",
		distinct=True,
	)
	if not addresses:
		return None
	primary = frappe.db.get_value(
		"Address", {"name": ["in", addresses], "is_primary_address": 1}, "name", order_by="modified desc"
	)
	return primary or frappe.db.get_value("Address", {"name": ["in", addresses]}, "name", order_by="modified desc")


def _address_was_deleted(doc):
	# after this Lead was made: the number of a deleted Lead can be used again
	return frappe.db.exists(
		"Deleted Document",
		{
			"deleted_doctype": "Address",
			"creation": [">", doc.creation],
			"data": ["like", f'%"link_name": "{doc.name}"%'],
		},
	)


def address_to_lead(doc, method=None):
	"""An Address added or saved on a Lead (the + Address button) fills the Lead's Address & Contacts fields
	from the primary Address of that Lead (the latest when none is primary). Only the Address that is the
	Lead's current one is copied, so an older Address does not overwrite the fields."""
	meta = frappe.get_meta("Lead")
	for link in doc.get("links") or []:
		if link.link_doctype != "Lead" or not link.link_name:
			continue
		if frappe.db.get_value("Lead", link.link_name, "status") == CONVERTED:
			continue  # kept as it was; the Address belongs to the Customer now
		current = _current_address(link.link_name)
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
