"""Lead form, Address & Contacts: paired columns (Address Line 1 | City, State | Country, address and
contact cards side by side). Frappe lays a section out column by column, so each pair is its own
(unlabelled) section: two section breaks and one column break are added, and the field order of the
Address block is set with a Property Setter (DocType field_order), which keeps every other field where
it is. Fields that a site does not have are skipped."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

NEW_FIELDS = {
	"Lead": [
		{"fieldname": "alt_address_row_2", "fieldtype": "Section Break", "insert_after": "city"},
		{"fieldname": "alt_address_col_2", "fieldtype": "Column Break", "insert_after": "state"},
		{"fieldname": "alt_address_row_3", "fieldtype": "Section Break", "insert_after": "country"},
	]
}

# the Address & Contacts block, top to bottom and left to right
ADDRESS_BLOCK = [
	"address_section",
	"address_line1",
	"column_break_38",
	"city",
	"alt_address_row_2",
	"state",
	"alt_address_col_2",
	"country",
	"alt_address_row_3",
	"address_html",
	"column_break2",
	"contact_html",
]


def execute():
	if not frappe.db.exists("DocType", "Lead"):
		return
	# ignore_validate: Frappe validates the whole Lead on every Custom Field save, which a site with an
	# unrelated invalid default (Lead naming_series) would refuse; these three fields are fine on their own
	for doctype, fields in NEW_FIELDS.items():
		for df in fields:
			if frappe.db.exists("Custom Field", f"{doctype}-{df['fieldname']}"):
				continue
			create_custom_field(doctype, df, ignore_validate=True)

	meta = frappe.get_meta("Lead")
	present = [f.fieldname for f in meta.fields]
	if "address_section" not in present:
		return
	block = [f for f in ADDRESS_BLOCK if f in present]
	others = [f for f in present if f not in block]
	at = present.index("address_section") - sum(1 for f in present[: present.index("address_section")] if f in block)
	order = others[:at] + block + others[at:]

	make_property_setter(
		"Lead", None, "field_order", json.dumps(order), "Long Text", for_doctype=True, validate_fields_for_doctype=False
	)
	# the first row is a two-column section like the others (its old three-column width would push City aside)
	for section in ("address_section", "alt_address_row_2", "alt_address_row_3"):
		make_property_setter("Lead", section, "columns", "2", "Int", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Lead")
