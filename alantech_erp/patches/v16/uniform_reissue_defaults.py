# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Uniform reissue (ClickUp 14yr2e590xt).

* Employee Uniform Issue > Source: issues made before the field existed are Regular (yearly) issues.
* Uniform Issue Settings: the reissue deduction defaults (365 days, 12 months' service, Full Uniform
  Value), as the fields' defaults say; a Single's default is not stored until saved. Only fields
  never stored are set.
"""

import frappe

SETTINGS = "Uniform Issue Settings"
DEFAULTS = {
	"reissue_deduction_days": 365,
	"reissue_min_service_months": 12,
	"reissue_service_deduction_rule": "Full Uniform Value",
}


def execute():
	frappe.db.sql(
		"""update `tabEmployee Uniform Issue` set source = 'Regular' where ifnull(source, '') = ''"""
	)
	for field, value in DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": SETTINGS, "field": field}):
			frappe.db.set_single_value(SETTINGS, field, value)
	frappe.clear_document_cache(SETTINGS, SETTINGS)
