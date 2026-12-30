# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead: Industry and Territory are mandatory for whoever saves one (form, API), as Enquiry Description is
(setup/enquiry_description.py); not for a Lead made in the background, e.g. from an email or the Zoho import.

Territory was filled with "All Territories" on every new Lead, so it would never have been empty. That default
is removed, once, and lead.js empties the same value coming from Selling Settings: the user picks the territory.
"""

import frappe
from frappe import _
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from alantech_erp.setup.saved_by_user import saved_by_user

FIELDS = ("industry", "territory")
FLAG = "alt_lead_industry_territory"
OLD_DEFAULT = "All Territories"


def execute():
	"""after_migrate, once: a field made optional again in Customize Form stays optional."""
	if frappe.db.get_default(FLAG):
		return
	for fieldname in FIELDS:
		# the form's red asterisk and check; the server's check is lead_validate
		make_property_setter("Lead", fieldname, "mandatory_depends_on", "eval:1", "Code", validate_fields_for_doctype=False)
	for name in frappe.get_all(
		"Property Setter",
		{"doc_type": "Lead", "field_name": "territory", "property": "default", "value": OLD_DEFAULT},
		pluck="name",
	):
		frappe.delete_doc("Property Setter", name, ignore_permissions=True, force=True)
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype="Lead")


def lead_validate(doc, method=None):
	missing = [
		doc.meta.get_label(f) for f in FIELDS if not doc.get(f) and doc.meta.get_field(f).mandatory_depends_on
	]
	if missing and saved_by_user("Lead"):
		frappe.throw(
			_("Enter {0} of the lead.").format(frappe.bold((" " + _("and") + " ").join(_(label) for label in missing))),
			frappe.MandatoryError,
			title=_("Required"),
		)
