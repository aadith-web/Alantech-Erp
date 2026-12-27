# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: the names in the app's own Lead Source list go to the list the forms pick from (UTM Source, shown as
"Lead Source", setup/lead_source_labels.py). The Zoho import had put them in the first one. Nothing is deleted."""

import frappe


def execute():
	if not (frappe.db.exists("DocType", "UTM Source") and frappe.db.table_exists("Lead Source")):
		return
	added = 0
	for name in frappe.get_all("Lead Source", filters={"enabled": 1}, pluck="name"):
		if not frappe.db.exists("UTM Source", name):
			frappe.get_doc({"doctype": "UTM Source", "name": name}).insert(ignore_permissions=True)
			added += 1
	print("Lead sources added to the list:", added)
