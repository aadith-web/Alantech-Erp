# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales tax template "VAT 5%" for customers outside India (GST Category Overseas).

One per company, with its own account "VAT 5%" under Duties and Taxes, apart from the GST accounts. It is not
the default and has no Tax Category or Tax Rule, so nothing fills it by itself: the user picks it in Sales Taxes
and Charges Template when VAT is needed. public/js/vat_template.js offers it for Overseas customers only.

Made once per company (after_migrate): changed, disabled or deleted on the site, it stays that way.
"""

import frappe

TITLE = "VAT 5%"
RATE = 5
TEMPLATE = "Sales Taxes and Charges Template"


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
