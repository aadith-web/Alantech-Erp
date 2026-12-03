# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Loan Rules — the require_loan_rule setting (LR-02).

ClickUp: https://app.clickup.com/t/14yr2e57ghd (parent 14yr2e57ghb)

A Check field on Frappe Lending's Lending Settings (this Lending version has no "Loan Settings";
never edit its JSON). It is the master switch for Loan Rules on Loan Applications with
Applicant Type = Employee (ClickUp 14yr2e58wyn):

    Off (default)  standard Lending behaviour: no Loan Rule is matched or checked; the application
                   is saved, submitted and approved without any checks.
    On             the matching Loan Rule's checks run on save, submit and approval; with no
                   matching rule, save and submit are blocked with NO_RULE_MESSAGE.

    execute()                after_migrate (hooks.py): creates / updates the field. Skipped when
                             Lending is not installed. Never touches the saved value.
    is_loan_rule_required()  read by the rule engine / Loan Application hooks (LR-04, LR-05).
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint

SETTINGS_DOCTYPE = "Lending Settings"
FIELDNAME = "require_loan_rule"

# message from the feature spec, shown when no rule covers the employee and the setting is on
NO_RULE_MESSAGE = "No loan policy covers you for this loan product. Contact HR."

CUSTOM_FIELDS = {
	SETTINGS_DOCTYPE: [
		{
			"fieldname": "employee_loan_rules_section",
			"label": "Employee Loan Rules",
			"fieldtype": "Section Break",
			"insert_after": "column_break_hwkk",
		},
		{
			"fieldname": FIELDNAME,
			"label": "Require Loan Rule",
			"fieldtype": "Check",
			"default": "0",
			"insert_after": "employee_loan_rules_section",
			"description": "When ticked, every employee Loan Application is checked against the "
			"matching Loan Rule (on save, submit and approval), and an application no enabled Loan "
			"Rule covers cannot be saved or submitted. When not ticked, Loan Rules are not applied: "
			"applications are saved and submitted without any Loan Rule checks.",
		},
	]
}


def execute():
	if not frappe.db.exists("DocType", SETTINGS_DOCTYPE):
		return  # Lending not installed on this site
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True)


def is_loan_rule_required() -> bool:
	"""True when Loan Rules are applied to employee loan applications (and a missing rule blocks)."""
	if not frappe.get_meta(SETTINGS_DOCTYPE).has_field(FIELDNAME):
		return False
	return bool(cint(frappe.db.get_single_value(SETTINGS_DOCTYPE, FIELDNAME)))


def no_rule_message() -> str:
	return _(NO_RULE_MESSAGE)
