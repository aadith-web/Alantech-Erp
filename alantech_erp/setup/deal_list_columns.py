# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Deal list: only fields that show on the Deal form are columns by default (public/js/opportunity_list.js).

Here, once: the fields ticked In List View are the same ones, and columns chosen for everybody before (List View
Settings) are cleared, so the default shows. Columns picked afterwards are kept, and so are the users' own layouts.
"""

import frappe

from alantech_erp.setup.zoho_layout import set_property

DOCTYPE = "Opportunity"
SHOWN = (
	"party_name", "opportunity_amount", "expected_closing", "sales_stage", "probability", "alt_expected_revenue",
	"alt_pipeline", "opportunity_type", "utm_source", "opportunity_owner", "status",
)
FLAG = "alt_deal_list_columns"


def execute():
	"""after_migrate"""
	if frappe.db.get_default(FLAG) or not frappe.db.exists("DocType", DOCTYPE):
		return
	for df in frappe.get_meta(DOCTYPE).fields:
		want = int(df.fieldname in SHOWN and not df.hidden)
		if int(df.in_list_view or 0) != want:
			set_property(DOCTYPE, df.fieldname, "in_list_view", str(want), "Check")
	if frappe.db.exists("List View Settings", DOCTYPE):
		frappe.db.set_value("List View Settings", DOCTYPE, "fields", None)
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype=DOCTYPE)
