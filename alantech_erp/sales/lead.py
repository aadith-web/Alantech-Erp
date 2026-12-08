"""Lead edits reach the Lead's Contact.

ERPNext makes the Contact (with the Lead's email, phone and mobile) only when the Lead is created,
so a later change to Email ID or Mobile No on the Lead never reached it. This copies the changed
values to the primary rows of every Contact linked to the Lead. A Contact saved here then passes on
to its customers (sales/customer_unique.py contact_on_update).

Lead (doc_events)
  on_update  Email ID / Mobile No / Phone changed -> the linked Contact's primary row
"""

import frappe
from erpnext.crm.doctype.lead.lead import Lead
from frappe.utils import cstr


class AlantechLead(Lead):
	"""ERPNext makes a Contact for a new Lead. A Lead with neither Mobile No nor Email ID gets none,
	so no empty Contact is left behind. The Contact is made later by on_update, once a save adds
	a Mobile No or Email ID to a Lead that has no Contact."""

	def create_contact(self):
		if not (cstr(self.mobile_no).strip() or cstr(self.email_id).strip()):
			return None
		return super().create_contact()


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
