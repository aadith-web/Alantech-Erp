import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Quotation levels 2 and 3: keep the picked approver apart from the one who acts now, so an
	Approval Delegation redirects these levels too. Updates the workflow steps and existing quotations."""
	if not frappe.db.exists("DocType", "Quotation"):
		return
	from alantech_erp.setup.sales_flow import PICKED_FIELDS

	create_custom_fields({"Quotation": PICKED_FIELDS}, update=True)
	for level in (2, 3):
		acting, picked = f"alt_level_{level}_user", f"alt_level_{level}_picked"
		frappe.db.set_value(
			"Approval Flow Step",
			{"parenttype": "Workflow", "picked_field": acting, "acting_field": acting},
			"picked_field",
			picked,
			update_modified=False,
		)
		if frappe.db.has_column("Quotation", acting):
			frappe.db.sql(f"update `tabQuotation` set `{picked}` = `{acting}` where ifnull(`{picked}`, '') = ''")
