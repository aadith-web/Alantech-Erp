# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Customer form: who sees what, and where.

  Accounting tab, Account Manager   shown to the accounts roles only (ACCOUNTS_ROLES)
  Settings tab                      shown to a System Manager only, once the customer is saved
  Industry                          in Details, after Territory (was in More Info)
  More Info                         References: Lead, Opportunity, Campaign; Other Information: Website, Description

Display only: credit limits, default accounts and the account manager's access keep working for everybody, and
nobody's rights change. Applied once (after_migrate); changes in Customize Form are kept afterwards.
"""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

FLAG = "alt_customer_layout"
TAX_ID_FLAG = "alt_customer_tax_id_overseas"
BILLING_FLAG = "alt_customer_billing_label"
DETAILS_FLAG = "alt_customer_overview_after_more_info"
SETTINGS_FLAG = "alt_customer_settings_system_manager"
ACCOUNTS_ROLES = (
	"Accounts User", "Accounts Manager", "Accounts Head", "Accounts Executive", "Accountant", "Finance Manager",
)
ACCOUNTS_ONLY = ("accounting_tab", "account_manager")


def execute():
	_layout()
	_settings_for_system_manager()
	_details_first()
	_billing_label()
	_tax_id_overseas_only()


def _billing_label():
	"""Once: the section Defaults of Details (Billing Currency, Price List) is called Billing."""
	if frappe.db.get_default(BILLING_FLAG):
		return
	section = None
	for df in frappe.get_meta("Customer").fields:
		if df.fieldtype in ("Section Break", "Tab Break"):
			section = df
		elif df.fieldname == "default_currency":
			break
	if section and section.fieldtype == "Section Break":
		make_property_setter("Customer", section.fieldname, "label", "Billing", "Data", validate_fields_for_doctype=False)
	frappe.db.set_default(BILLING_FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def _details_first():
	"""Once: a Customer opens on Details, the first tab; Overview comes after More Info."""
	if frappe.db.get_default(DETAILS_FLAG):
		return
	fields = frappe.get_meta("Customer").fields
	tabs = [df.fieldname for df in fields if df.fieldtype == "Tab Break"]
	if {"overview_tab", "more_info_tab"} <= set(tabs):
		blocks = {None: []}
		tab = None
		for df in fields:
			if df.fieldtype == "Tab Break":
				tab = df.fieldname
				blocks[tab] = []
			blocks[tab].append(df.fieldname)
		overview = blocks.pop("overview_tab")
		order = [f for name, block in blocks.items() for f in (block + overview if name == "more_info_tab" else block)]
		make_property_setter(
			"Customer", None, "field_order", json.dumps(order), "Data", for_doctype=True, validate_fields_for_doctype=False
		)
	frappe.db.set_default(DETAILS_FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def _tax_id_overseas_only():
	"""Once: Tax ID (VAT / TRN number) is for an Overseas customer; a Local one has its GSTIN and PAN."""
	if frappe.db.get_default(TAX_ID_FLAG):
		return
	_set(frappe.get_meta("Customer"), "tax_id", "depends_on", "eval:doc.alt_tax_type=='Overseas'", "Code")
	frappe.db.set_default(TAX_ID_FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def _settings_for_system_manager():
	"""Once: Settings (Disabled, Is Frozen, Block Customer) was shown to everybody."""
	if frappe.db.get_default(SETTINGS_FLAG):
		return
	meta = frappe.get_meta("Customer")
	_set(meta, "settings_tab", "depends_on", 'eval:!doc.__islocal && frappe.user.has_role("System Manager")', "Code")
	frappe.db.set_default(SETTINGS_FLAG, "1")
	frappe.clear_cache(doctype="Customer")


def _layout():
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
