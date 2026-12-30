# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer form: who sees what, and where.

  Accounting tab, Account Manager   shown to the accounts roles only (ACCOUNTS_ROLES)
  Settings tab                      shown once the customer is saved
  Industry                          in Details, after Territory (was in More Info)
  More Info                         References: Lead, Opportunity, Campaign; Other Information: Website, Description

Display only: credit limits, default accounts and the account manager's access keep working for everybody, and
nobody's rights change. Applied once (after_migrate); changes in Customize Form are kept afterwards.
"""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

FLAG = "alt_customer_layout"
ACCOUNTS_ROLES = (
	"Accounts User", "Accounts Manager", "Accounts Head", "Accounts Executive", "Accountant", "Finance Manager",
)
ACCOUNTS_ONLY = ("accounting_tab", "account_manager")


def execute():
	if frappe.db.get_default(FLAG):
		return
	frappe.clear_cache(doctype="Customer")
	meta = frappe.get_meta("Customer")
	for_accounts = f"eval:frappe.user.has_role({json.dumps(list(ACCOUNTS_ROLES))})"
	for fieldname in ACCOUNTS_ONLY:
		_set(meta, fieldname, "depends_on", for_accounts, "Code")
	_set(meta, "settings_tab", "depends_on", "eval:!doc.__islocal", "Code")
	_set(meta, "section_break_objq", "label", "Other Information", "Data")

	order = [df.fieldname for df in meta.fields]
	_move(order, "industry", "territory")
	# References, in three columns
	_move(order, "opportunity_name", "lead_name")
	_move(order, "alt_campaign", "opportunity_name")
	_move(order, "website", "section_break_objq")
	_move(order, "customer_details", "website")
	make_property_setter(
		"Customer", None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
	)
	frappe.db.set_default(FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def _set(meta, fieldname, prop, value, fieldtype):
	if meta.get_field(fieldname):
		make_property_setter("Customer", fieldname, prop, value, fieldtype, validate_fields_for_doctype=False)


def _move(order, fieldname, after):
	if fieldname in order and after in order:
		order.remove(fieldname)
		order.insert(order.index(after) + 1, fieldname)
