# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Lead list: Lead Name, Organisation Name, Notes, Open Activities, Status, Territory, Industry,
Enquiry/Description, ID, Mobile No, Email ID, Created On by default.

public/js/lead_list.js draws them while no columns are chosen. Here, once: the fields ticked In List View are the
same ones, and columns chosen for everybody before (List View Settings) are cleared, so the default shows. Columns
picked afterwards are kept, and so are the users' own saved layouts.
"""

import frappe

from alantech_erp.setup.zoho_layout import set_property

DOCTYPE = "Lead"
SHOWN = ("company_name", "status", "territory", "industry", "enquiry_description", "mobile_no", "email_id")
FLAG = "alt_lead_list_columns_2"


def execute():
	"""after_migrate"""
	if frappe.db.get_default(FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	for df in frappe.get_meta(DOCTYPE).fields:
		want = int(df.fieldname in SHOWN)
		if int(df.in_list_view or 0) != want:
			set_property(DOCTYPE, df.fieldname, "in_list_view", str(want), "Check")
	if frappe.db.exists("List View Settings", DOCTYPE):
		frappe.db.set_value("List View Settings", DOCTYPE, "fields", None)
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)
