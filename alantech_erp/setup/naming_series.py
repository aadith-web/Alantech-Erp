# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Series (naming_series) hidden on every DocType: on create, edit and import; IDs generated automatically.

* hide_all (after_migrate, and after HR / Selling / Buying / Stock Settings are saved, because their
  "name by Naming Series" option makes the field visible and mandatory again): for every DocType with a
  naming_series field (standard or custom, not child tables or singles), Property Setters
  hidden = 1 and reqd = 0, and a default = the first series option when the field has none. Only
  properties that differ are written, so a migrate without changes writes nothing.
* The ID still comes from the series: the form fills the hidden field with its default, and Frappe's
  naming uses the default series when it is empty (frappe.model.naming.set_name_by_naming_series).
  A DocType with several series (e.g. Sales Invoice and its returns) always uses its default one.
* Import: the Series column is not offered in the import / export column picker
  (public/js/data_import.js) and is dropped from templates (download_template); a file that still has
  the column imports as before.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils import cint

FIELD = "naming_series"
SETTINGS = ("HR Settings", "Selling Settings", "Buying Settings", "Stock Settings")


def doctypes_with_series():
	DocField, CustomField, DocType = (frappe.qb.DocType(d) for d in ("DocField", "Custom Field", "DocType"))
	standard = (
		frappe.qb.from_(DocField).join(DocType).on(DocType.name == DocField.parent)
		.select(DocField.parent)
		.where((DocField.fieldname == FIELD) & (DocField.parenttype == "DocType") & (DocType.istable == 0) & (DocType.issingle == 0))
	).run(pluck=True)
	custom = (
		frappe.qb.from_(CustomField).join(DocType).on(DocType.name == CustomField.dt)
		.select(CustomField.dt)
		.where((CustomField.fieldname == FIELD) & (DocType.istable == 0) & (DocType.issingle == 0))
	).run(pluck=True)
	return sorted(set(standard) | set(custom))


def first_option(options):
	return next((o.strip() for o in (options or "").split("\n") if o.strip()), None)


def hide(doctype):
	"""Returns True when a property was changed."""
	field = frappe.get_meta(doctype).get_field(FIELD)
	if not field:
		return False
	changes = []
	if not cint(field.hidden):
		changes.append(("hidden", 1, "Check"))
	if cint(field.reqd):
		changes.append(("reqd", 0, "Check"))
	default = first_option(field.options)
	if not field.default and default:
		changes.append(("default", default, "Text"))
	for prop, value, prop_type in changes:
		make_property_setter(doctype, FIELD, prop, value, prop_type, validate_fields_for_doctype=False)
	return bool(changes)


def hide_all(doc=None, method=None):
	changed = [doctype for doctype in doctypes_with_series() if hide(doctype)]
	for doctype in changed:
		frappe.clear_cache(doctype=doctype)
	return changed


def execute():
	hide_all()
