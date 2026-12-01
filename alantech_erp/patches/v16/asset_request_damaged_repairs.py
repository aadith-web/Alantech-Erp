"""Damaged returns approved before the change get their Asset Repair now (ClickUp 14yr2e58th7):
an approved Return inspected as Damaged opens the repair on approval (setup/asset_request_return.py),
unless a submitted handover already made one for that asset."""

import frappe

from alantech_erp.setup.asset_request_return import make_request_repair


def execute():
	from alantech_erp.setup.asset_request_return import execute as make_fields

	make_fields()  # after_migrate runs after the patches: the Asset Repair > Asset Request field first
	requests = frappe.get_all(
		"Asset Request",
		filters={"request_type": "Return", "status": "Approved", "docstatus": 1, "alt_condition": "Damaged"},
		pluck="name",
	)
	for name in requests:
		request = frappe.get_doc("Asset Request", name)
		handled = frappe.db.sql(
			"""select i.asset_repair from `tabEmployee Asset Handover Item` i
			join `tabEmployee Asset Handover` h on h.name = i.parent
			where h.asset_request = %s and h.docstatus = 1 and i.asset = %s and ifnull(i.asset_repair, '') != ''""",
			(name, request.asset),
		)
		if handled:
			frappe.db.set_value("Asset Repair", handled[0][0], "alt_asset_request", name)
			continue
		make_request_repair(request)
