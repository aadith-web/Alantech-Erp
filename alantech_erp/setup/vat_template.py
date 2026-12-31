# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales tax template "VAT 5%" for customers outside India (GST Category Overseas).

One per company, with its own account "VAT 5%" under Duties and Taxes, apart from the GST accounts. It is not
the default and has no Tax Category or Tax Rule, so nothing fills it by itself.

Tax is chosen per item (sales/item_taxes.py): the user picks the Item Tax Template "VAT 5%" as Tax of the row when VAT is
needed; its line is on the same account. public/js/item_taxes.js offers it except for Local customers.

Made once per company (after_migrate): changed, disabled or deleted on the site, it stays that way.
"""

import frappe

from alantech_erp.sales.item_taxes import get_gst_accounts

TITLE = "VAT 5%"
RATE = 5
TEMPLATE = "Sales Taxes and Charges Template"
ITEM_TEMPLATE = "Item Tax Template"


def execute():
	for company in frappe.get_all("Company", filters={"is_group": 0}, fields=["name", "abbr", "default_currency"]):
		flag = f"alt_vat_template_{frappe.scrub(company.name)}"
		if frappe.db.get_default(flag):
			continue
		if not frappe.db.exists(TEMPLATE, {"title": TITLE, "company": company.name}):
			account = vat_account(company)
			if not account:
				print(f"{TITLE} for {company.name} not made: no Duties and Taxes group in its Chart of Accounts.")
				continue  # tried again on the next migrate
			make_template(company.name, account)
		frappe.db.set_default(flag, "1")
	for company in frappe.get_all("Company", filters={"is_group": 0}, fields=["name", "abbr", "default_currency"]):
		item_template(company)


def item_template(company):
	"""Once per company, and once more when India Compliance came later: its GST accounts are "not applicable" in it."""
	gst = [account for account in sorted(get_gst_accounts()) if frappe.get_cached_value("Account", account, "company") == company.name]
	flag = f"alt_vat_item_template_{frappe.scrub(company.name)}{'_gst' if gst else ''}"
	if frappe.db.get_default(flag):
		return
	name = frappe.db.get_value(ITEM_TEMPLATE, {"title": TITLE, "company": company.name})
	if not name and frappe.db.get_default(flag.removesuffix("_gst")):
		return  # deleted on the site
	account = vat_account(company)
	if not account:
		return
	doc = frappe.get_doc(ITEM_TEMPLATE, name) if name else frappe.new_doc(ITEM_TEMPLATE, title=TITLE, company=company.name)
	if doc.meta.has_field("gst_treatment"):
		doc.gst_treatment = "Non-GST"
	have = {row.tax_type for row in doc.get("taxes") or []}
	if account not in have:
		doc.append("taxes", {"tax_type": account, "tax_rate": RATE})
	for gst_account in gst:
		if gst_account not in have:
			doc.append("taxes", {"tax_type": gst_account, "tax_rate": 0, "not_applicable": 1})
	doc.save(ignore_permissions=True)
	frappe.db.set_default(flag, "1")


def vat_account(company):
	existing = frappe.db.get_value("Account", {"account_name": TITLE, "company": company.name, "is_group": 0})
	if existing:
		return existing
	group = {"company": company.name, "is_group": 1, "root_type": "Liability"}
	parent = frappe.db.get_value("Account", {**group, "account_name": "Duties and Taxes"}) or frappe.db.get_value(
		"Account", {**group, "account_type": "Tax"}, order_by="lft"
	)
	if not parent:
		return None
	account = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": TITLE,
			"parent_account": parent,
			"company": company.name,
			"account_type": "Tax",
			"tax_rate": RATE,
			"account_currency": company.default_currency,
		}
	)
	account.insert(ignore_permissions=True)
	return account.name


def make_template(company, account):
	frappe.get_doc(
		{
			"doctype": TEMPLATE,
			"title": TITLE,
			"company": company,
			"is_default": 0,
			"taxes": [
				{
					"charge_type": "On Net Total",
					"account_head": account,
					"description": TITLE,
					"rate": RATE,
					"cost_center": frappe.get_cached_value("Company", company, "cost_center"),
				}
			],
		}
	).insert(ignore_permissions=True)
