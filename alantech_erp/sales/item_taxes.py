# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Tax is chosen per item only (Tax: the Item Tax Template of the row). The lines of the Taxes and Charges table are
made from it, on every sales and purchase document:

  GST        India Compliance decides from company, party and place of supply whether it is CGST + SGST, IGST or
             nothing (export without payment of GST, supplier without GSTIN...). Its lines are kept in step here, the
             rate comes from the item's template. A row without a template has the rate of the GST template.
  others     (VAT 5%) one line for each account of the items' templates; gone when no item uses it any more
  by hand    lines a user added (freight, a fixed amount) are never touched

The form asks for the same lines while it is filled in (get_tax_lines, public/js/item_taxes.js)."""

import frappe
from frappe import _
from frappe.utils import cint, flt

SALES = ("Quotation", "Sales Order", "Delivery Note", "Sales Invoice")
PURCHASE = ("Supplier Quotation", "Purchase Order", "Purchase Receipt", "Purchase Invoice")
DOCTYPES = SALES + PURCHASE
MARK = "set_by_item_tax_template"


class ItemTaxes:
	"""extend_doctype_class of DOCTYPES"""

	def calculate_taxes_and_totals(self):
		sync_tax_lines(self)
		calculator()(self)
		if self.doctype in ("Sales Order", "Delivery Note", "Sales Invoice"):  # as AccountsController does
			self.calculate_commission()
			self.calculate_contribution()


def calculator():
	from erpnext.controllers.taxes_and_totals import calculate_taxes_and_totals

	class Totals(calculate_taxes_and_totals):
		def validate_item_tax_template(self):
			"""ERPNext puts the Item's own template back when another one is picked in the row; here the picked one
			counts (VAT 5% for a customer abroad). It must still be enabled and of this company."""
			if getattr(self, "ignore_tax_template_validation", False) or (self.doc.get("is_return") and self.doc.get("return_against")):
				return
			if self.doc.get("_action") in ("save", "submit"):
				check_templates(self.doc)

	return Totals


def check_templates(doc):
	"""As ERPNext does from 16.6x on; older versions have no function for it. Rows that keep their template are left alone."""
	before = doc.get_doc_before_save()
	kept = {row.name: row.get("item_tax_template") for row in before.get("items") or []} if before else {}
	for template in {row.get("item_tax_template") for row in doc.items if row.get("item_tax_template") != kept.get(row.name)} - {None, ""}:
		values = frappe.get_cached_value("Item Tax Template", template, ["disabled", "company"])
		if not values:  # Frappe's own link check names the row
			continue
		disabled, company = values
		if disabled:
			frappe.throw(_("Item Tax Template {0} is disabled").format(frappe.bold(template)))
		if company != doc.company:
			frappe.throw(_("Item Tax Template {0} does not belong to Company {1}").format(frappe.bold(template), frappe.bold(doc.company)))


def applies(doc):
	return (
		doc.doctype in DOCTYPES
		and not cint(doc.docstatus)
		and not (doc.get("is_return") and doc.get("return_against"))
		and not cint(doc.get("is_pos"))
		and doc.get("is_opening") != "Yes"
		and not doc.flags.dont_auto_add_taxes
		and doc.get("items")
	)


def sync_tax_lines(doc):
	if not applies(doc):
		return
	gst_accounts = get_gst_accounts()
	picked = accounts_of_items(doc, without=gst_accounts)
	wanted, template = gst_lines(doc, gst_accounts)
	taxes = list(doc.get("taxes") or [])
	kept = []
	for row in taxes:
		if row.account_head in gst_accounts:
			if wanted is None:  # India Compliance can not say (yet): as it is
				kept.append(row)
		elif not row.get(MARK) or row.account_head in picked:
			kept.append(row)
	if wanted is not None:
		current = [row for row in taxes if row.account_head in gst_accounts]
		if {row.account_head for row in current} == {row["account_head"] for row in wanted}:
			kept = [row for row in taxes if row in current or row in kept]
		else:
			kept = [*[line(row) for row in wanted], *kept]
			if doc.meta.has_field("taxes_and_charges"):
				doc.taxes_and_charges = template or None
	have = {row.account_head for row in kept}
	kept += [line({"account_head": account, "rate": 0, MARK: 1}) for account in picked if account not in have and account not in gst_accounts]
	if [id(row) for row in kept] != [id(row) for row in taxes]:
		doc.set("taxes", [])
		for row in kept:
			doc.append("taxes", row)


def line(values):
	row = frappe._dict(values)
	for field in ("name", "parent", "parentfield", "parenttype", "idx", "doctype"):
		row.pop(field, None)
	row.charge_type = row.charge_type or "On Net Total"
	row.description = row.description or frappe.get_cached_value("Account", row.account_head, "account_name")
	row.category = row.category or "Total"
	row.add_deduct_tax = row.add_deduct_tax or "Add"
	return row


def accounts_of_items(doc, without=()):
	"""Accounts the items' templates charge on, in the order of the items. `without`: not the templates that charge on one
	of these accounts: a GST template also lists the refund and reverse charge accounts, its lines are India Compliance's."""
	accounts = {}
	for template in {item.get("item_tax_template"): 1 for item in doc.items if item.get("item_tax_template")}:
		if not frappe.db.exists("Item Tax Template", template):
			continue
		charged = [row for row in frappe.get_cached_doc("Item Tax Template", template).taxes if not row.get("not_applicable") and flt(row.tax_rate)]
		if any(row.tax_type in without for row in charged):
			continue
		for row in charged:
			if frappe.get_cached_value("Account", row.tax_type, "company") == doc.company:
				accounts[row.tax_type] = 1
	return list(accounts)


# --- GST ---
def has_india_compliance():
	return "india_compliance" in frappe.get_installed_apps()


def get_gst_accounts():
	if not has_india_compliance():
		return set()
	from india_compliance.gst_india.utils import get_gst_account_gst_tax_type_map

	return set(get_gst_account_gst_tax_type_map())


def gst_lines(doc, gst_accounts):
	"""(lines, template) of India Compliance for this document; (None, None) when it can not say."""
	if not gst_accounts:
		return None, None
	from india_compliance.gst_india.overrides import transaction

	# _get_gst_details came with 16.14; before that the public function had no permission check of its own
	get_details = getattr(transaction, "_get_gst_details", None) or transaction.get_gst_details
	details = get_details(
		frappe._dict(doc.as_dict()), doc.doctype, doc.company, update_place_of_supply=not doc.get("place_of_supply")
	)
	if "taxes" not in details:
		return None, None
	return [row for row in details.taxes or [] if row.get("account_head") in gst_accounts], details.get("taxes_and_charges")


# --- the Tax a user picked stays ---
# ERPNext asks for the item's own template again whenever a rate, the company or the tax category changes, and writes
# the answer in the row: VAT 5% picked for a customer abroad went back to the item's GST.
def is_picked(ctx):
	"""The row's template is usable and not one of the item's own (Item or its groups): a user chose it."""
	template, item_code = ctx.get("item_tax_template"), ctx.get("item_code")
	if not template or not isinstance(template, str) or not item_code or not isinstance(item_code, str):
		return False
	values = frappe.get_cached_value("Item Tax Template", template, ["disabled", "company"])
	if not values or values[0] or values[1] != ctx.get("company") or not frappe.db.exists("Item", item_code):
		return False
	item = frappe.get_cached_doc("Item", item_code)
	own = {row.item_tax_template for row in item.get("taxes") or []}
	group = item.item_group
	while group:
		group = frappe.get_cached_doc("Item Group", group)
		own.update(row.item_tax_template for row in group.get("taxes") or [])
		group = group.parent_item_group
	return template not in own


@frappe.whitelist()
def get_item_tax_template(ctx: str | dict | None = None, args: str | dict | None = None):
	from erpnext.stock.get_item_details import get_item_tax_template as standard

	ctx = frappe._dict(frappe.parse_json(ctx or args) or {})
	return ctx.item_tax_template if is_picked(ctx) else standard(ctx)


@frappe.whitelist()
def get_item_tax_info(
	doc: str | dict, tax_category: str | None = None, item_codes: str | list | None = None,
	item_rates: str | dict | None = None, item_tax_templates: str | dict | None = None,
):
	from erpnext.stock.get_item_details import get_item_tax_info as standard

	doc = frappe._dict(frappe.parse_json(doc))
	templates = frappe.parse_json(item_tax_templates) or {}
	rows = [
		row for row in frappe.parse_json(item_codes) or []
		if row and not is_picked({"item_code": row[0], "item_tax_template": templates.get(row[1]), "company": doc.company})
	]
	return standard(doc, tax_category, rows, frappe.parse_json(item_rates) or {}, templates)


# --- form ---
@frappe.whitelist(methods=["POST"])
def get_tax_lines(doc: str | dict):
	"""The tax lines of a form being filled in, and why there is no tax although one is chosen."""
	values = frappe.parse_json(doc)
	if values.get("doctype") not in DOCTYPES:
		frappe.throw(_("Not a document with item taxes."))
	doctype = values["doctype"]
	if not (frappe.has_permission(doctype, "create") or frappe.has_permission(doctype, "write")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	party = "customer" if doctype in SALES else "supplier"
	if doctype == "Quotation":
		values["customer"] = values.get("party_name") if values.get("quotation_to") == "Customer" else None
	if values.get(party) and not frappe.has_permission(party.title(), "read", values[party]):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	document = frappe.get_doc(values)
	document.docstatus = 0
	sync_tax_lines(document)
	fields = ("charge_type", "account_head", "description", "rate", "tax_amount", "row_id", "cost_center", "category",
		"add_deduct_tax", "included_in_print_rate", "gst_tax_type", MARK)
	return {
		"taxes": [{f: row.get(f) for f in fields if row.get(f) is not None} | {"name": row.get("name")} for row in document.get("taxes") or []],
		"taxes_and_charges": document.get("taxes_and_charges"),
		"note": why_no_tax(document),
	}


def why_no_tax(doc):
	"""One sentence when an item has a tax with a rate and the document has no line for it."""
	picked = accounts_of_items(doc)
	have = {row.account_head for row in doc.get("taxes") or []}
	if not picked or have.intersection(picked):
		return None
	if not doc.get("company_gstin"):
		return _("GST is not added: the company's address has no GSTIN. Set it in the company's Address.")
	if doc.doctype in SALES:
		if doc.get("gst_category") in ("Overseas", "SEZ") and not cint(doc.get("is_export_with_gst")):
			return _("No GST: the customer is {0} and the export is without payment of GST. Choose VAT 5% as Tax if VAT is needed.").format(_(doc.gst_category))
		if not doc.get("customer_address") and not doc.get("place_of_supply"):
			return _("GST is added when the customer's state is known: choose the Billing Address.")
	else:
		if doc.get("gst_category") == "Registered Composition":
			return _("No GST: the supplier is under the Composition Scheme.")
		if not doc.get("supplier_gstin"):
			return _("No GST: the supplier has no GSTIN.")
	return _("GST does not apply to this document.")
