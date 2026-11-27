# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Asset list: show the Item Code column (ClickUp 14yr2e58nuj).

ERPNext's Asset list has an Item Code filter but no Item Code column, so assets of different
items with the same Asset Name (Mobile, Laptop, ...) can't be told apart in the list.
    execute()  after_migrate: Asset.item_code in_list_view.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPE = "Asset"
LIST_FIELDS = ("item_code",)


def execute():
	for fieldname in LIST_FIELDS:
		make_property_setter(DOCTYPE, fieldname, "in_list_view", 1, "Check",
			validate_fields_for_doctype=False)
	frappe.clear_cache(doctype=DOCTYPE)
