# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: remove the Sales Order "Order For" custom field (Project / Individual Item Order): Order Type says it.

Fixtures do not delete custom fields. The column and the values of old orders stay in the database.
"""

import frappe

FIELD = "Sales Order-alt_order_category"


def execute():
	if not frappe.db.exists("Custom Field", FIELD):
		return
	frappe.delete_doc("Custom Field", FIELD, force=1, ignore_permissions=True)
	frappe.clear_cache(doctype="Sales Order")
