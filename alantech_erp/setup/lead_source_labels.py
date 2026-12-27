# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""One name, "Lead Source", for where a lead came from.

ERPNext keeps it in the field utm_source (label "Source") of the Lead, Deal, Quotation, Sales Order and the
documents after them, picked from the list "UTM Source". Users see "Lead Source" for both: the field's label by
Property Setter, the list's name by a Translation record for English (as setup/deal_labels.py does for Deal).
The doctype stays UTM Source underneath.

The app's own doctype Lead Source is not used by any form: it is left out of the search, and its names were
copied to the UTM Source list (patches/v16/one_lead_source_list.py).

Runs after migrate (hooks.py after_migrate); re-running only updates the records.
"""

import frappe

from alantech_erp.setup.deal_labels import _upsert

LIST = "UTM Source"
LABEL = "Lead Source"


def source_fields():
	"""(doctype, fieldname) of every standard field picked from the list."""
	return frappe.get_all(
		"DocField", filters={"fieldtype": "Link", "options": LIST}, fields=["parent", "fieldname"], as_list=True
	)


def execute():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	if not frappe.db.exists("DocType", LIST):
		return
	for doctype, fieldname in source_fields():
		if frappe.get_meta(doctype).get_label(fieldname) != LABEL:
			make_property_setter(doctype, fieldname, "label", LABEL, "Data", validate_fields_for_doctype=False)
			frappe.clear_cache(doctype=doctype)
	_upsert(LIST, LABEL)
