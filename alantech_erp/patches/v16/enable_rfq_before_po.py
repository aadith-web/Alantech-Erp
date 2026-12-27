import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from alantech_erp.setup.purchase_flow import CUSTOM_FIELDS


def execute():
	create_custom_fields({"Company": CUSTOM_FIELDS["Company"]}, update=True)
	for company in frappe.get_all("Company", pluck="name"):
		frappe.db.set_value("Company", company, "alt_require_rfq_before_po", 1)