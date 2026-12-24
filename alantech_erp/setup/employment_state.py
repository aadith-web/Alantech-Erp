# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employment State of a Salary Structure Assignment is Kerala unless another one is chosen.

It is India Payroll's field (`employment_state`), read for Professional Tax and Labour Welfare Fund. The
Employee popups set it already (setup/salary_structure_popup.py); this covers the assignment form (field
default, after_migrate) and every other way to make one: import, API, bulk assignment (before_validate).
Without India Payroll there is no such field and nothing happens.
"""

import frappe

from alantech_erp.setup.salary_structure_popup import DEFAULT_EMPLOYMENT_STATE, DOCTYPE, EMPLOYMENT_STATE


def set_employment_state(doc, method=None):
	"""Salary Structure Assignment.before_validate. A submitted assignment keeps what it has."""
	before = doc.get_doc_before_save()
	if doc.docstatus == 2 or (before and before.docstatus == 1):
		return
	if doc.meta.has_field(EMPLOYMENT_STATE) and not doc.get(EMPLOYMENT_STATE):
		doc.set(EMPLOYMENT_STATE, DEFAULT_EMPLOYMENT_STATE)


def execute():
	"""after_migrate: the form opens with Kerala. A default already set on the site is kept."""
	field = frappe.get_meta(DOCTYPE).get_field(EMPLOYMENT_STATE)
	if not field or field.default:
		return
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(
		DOCTYPE, EMPLOYMENT_STATE, "default", DEFAULT_EMPLOYMENT_STATE, "Text", validate_fields_for_doctype=False
	)
