# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Session Log Settings > Mark Absent Without Check-in: on, as its default says (a new Check field
on a Single reads 0 until saved). Only when the value was never stored."""

import frappe


def execute():
	DT, FIELD = "Session Log Settings", "mark_absent_without_checkin"
	if frappe.db.exists("Singles", {"doctype": DT, "field": FIELD}):
		return
	frappe.db.set_single_value(DT, FIELD, 1)
