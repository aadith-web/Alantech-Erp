"""Default list sort: newest first (Created On, descending) for every DocType.

after_migrate: sets DocType.sort_field = creation and DocType.sort_order = DESC as a Property
Setter on each normal (non-child, non-single) DocType, so every list opens newest first for all
users. A user's own sort, saved when they click a column header, still overrides this default
(Frappe stores it in __UserSettings); patches/v16/default_list_sort_creation.py clears those
saved sorts once.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DEFAULT_SORT_FIELD = "creation"
DEFAULT_SORT_ORDER = "DESC"


def apply_default_list_sort():
	"""after_migrate: newest first by Created On for all list views."""
	doctypes = frappe.get_all(
		"DocType",
		filters={"istable": 0, "issingle": 0},
		fields=["name", "sort_field", "sort_order"],
	)
	changed = False
	for dt in doctypes:
		if dt.sort_field == DEFAULT_SORT_FIELD and (dt.sort_order or "").upper() == DEFAULT_SORT_ORDER:
			continue
		make_property_setter(
			dt.name, None, "sort_field", DEFAULT_SORT_FIELD, "Data", for_doctype=True
		)
		make_property_setter(
			dt.name, None, "sort_order", DEFAULT_SORT_ORDER, "Select", for_doctype=True
		)
		changed = True

	if changed:
		frappe.clear_cache()
