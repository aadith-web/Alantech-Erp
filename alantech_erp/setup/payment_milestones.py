# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Payment milestones whose percentages are typed in the Quotation or Sales Order.

ERPNext's Payment Terms Template has fixed percentages (100% together). The tick "Percentage Entered by User"
makes one without: it only lists the milestones. Picked in a document, its rows come with 0%, the user types the
percentages (public/js/payment_milestones.js) and saving

  * asks for 100% together,
  * takes out the milestones left at 0%.

A Sales Order made from the Quotation gets the same milestones and percentages.

Made once (after_migrate): the seven Payment Terms and the template "Payment Milestones". Credit Days are only the
first proposal for the due dates, one per milestone as ERPNext refuses two rows with the same due date; they can be
changed in the template, and the dates in each document.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import add_days, cint, date_diff, flt, getdate

TEMPLATE = "Payment Terms Template"
FIELD = "alt_user_percentage"
NAME = "Payment Milestones"
DAYS = "Day(s) after invoice date"
MILESTONES = (
	("Advance", 0),
	("Against Proforma Invoice", 7),
	("Before Delivery", 30),
	("After Delivery", 45),
	("After Installation", 60),
	("After Commissioning", 75),
	("Retention", 365),
)
FLAG = "alt_payment_milestones"
COPIED = (
	"payment_term", "description", "invoice_portion", "mode_of_payment", "due_date_based_on", "credit_days",
	"credit_months", "discount_type", "discount", "discount_validity_based_on", "discount_validity",
)


def execute():
	"""after_migrate"""
	if not frappe.db.exists("DocType", TEMPLATE):
		return
	create_custom_fields(
		{
			TEMPLATE: [
				{
					"fieldname": FIELD,
					"label": "Percentage Entered by User",
					"fieldtype": "Check",
					"insert_after": "template_name",
					"description": "Leave the percentages here at 0: they are typed in each Quotation or Sales Order",
				}
			]
		}
	)
	if frappe.db.get_default(FLAG):
		return
	for term, days in MILESTONES:
		if not frappe.db.exists("Payment Term", term):
			frappe.get_doc(
				{"doctype": "Payment Term", "payment_term_name": term, "due_date_based_on": DAYS, "credit_days": days}
			).insert(ignore_permissions=True)
	if not frappe.db.exists(TEMPLATE, NAME):
		frappe.get_doc(
			{
				"doctype": TEMPLATE,
				"template_name": NAME,
				FIELD: 1,
				"terms": [
					{"payment_term": term, "invoice_portion": 0, "due_date_based_on": DAYS, "credit_days": days}
					for term, days in MILESTONES
				],
			}
		).insert(ignore_permissions=True)
	frappe.db.set_default(FLAG, "1")


class AlantechPaymentTermsTemplate:
	"""Added to ERPNext's Payment Terms Template (hooks.py extend_doctype_class)."""

	def validate_invoice_portion(self):
		if not cint(self.get(FIELD)):
			return super().validate_invoice_portion()
		for row in self.terms:
			row.invoice_portion = 0


def by_user(template):
	return bool(
		template
		and frappe.get_meta(TEMPLATE).has_field(FIELD)
		and cint(frappe.get_cached_value(TEMPLATE, template, FIELD))
	)


def before_validate(doc, method=None):
	"""Quotation, Sales Order, Sales Invoice"""
	if doc.docstatus == 2 or not by_user(doc.get("payment_terms_template")):
		return
	rows = doc.get("payment_schedule") or []
	if not rows and doc.doctype == "Sales Invoice":
		return  # ERPNext takes them from the Sales Order
	total = flt(sum(flt(row.invoice_portion) for row in rows), 2)
	if total != 100:
		frappe.throw(
			_("The percentages in the Payment Schedule are {0}% together. Enter them for the milestones so that they are 100%.").format(
				frappe.bold(f"{total:g}")
			),
			title=_("Payment Schedule"),
		)
	kept = [row for row in rows if flt(row.invoice_portion)]
	if len(kept) != len(rows):
		doc.set("payment_schedule", kept)
		for idx, row in enumerate(kept, 1):
			row.idx = idx


def after_mapping(doc, method=None, source=None):
	"""Sales Order from a Quotation: ERPNext leaves its payment terms out."""
	if not source or source.doctype != "Quotation" or not by_user(source.get("payment_terms_template")):
		return
	doc.payment_terms_template = source.payment_terms_template
	doc.set("payment_schedule", [])
	date = getdate(doc.get("transaction_date"))
	moved = date_diff(date, source.transaction_date)
	total, base_total = (
		flt(doc.get("rounded_total") or doc.get("grand_total")),
		flt(doc.get("base_rounded_total") or doc.get("base_grand_total")),
	)
	for row in source.payment_schedule:
		portion = flt(row.invoice_portion)
		doc.append(
			"payment_schedule",
			{
				**{field: row.get(field) for field in COPIED},
				"due_date": add_days(row.due_date, moved),
				"payment_amount": total * portion / 100,
				"base_payment_amount": base_total * portion / 100,
			},
		)
