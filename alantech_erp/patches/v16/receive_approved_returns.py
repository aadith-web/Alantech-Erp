"""Returns approved before the change are taken back now (ClickUp 14yr2e58tav): approving a return
submits its Receipt handover (setup/asset_request_return.py receive_on_approval), so the asset leaves
the employee's assets. Requests whose employee no longer holds the asset are left as they are; one
that cannot be received is reported and skipped, so the migrate goes on."""

import frappe

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty
from alantech_erp.setup.asset_request_return import get_handover, receive_on_approval


def execute():
	for name in frappe.get_all(
		"Asset Request", filters={"request_type": "Return", "status": "Approved", "docstatus": 1}, pluck="name"
	):
		if get_handover(name, submitted_only=True):
			continue
		request = frappe.get_doc("Asset Request", name)
		if available_qty(request.asset, "Receipt", request.employee) <= 0:
			continue
		frappe.db.savepoint("receive_approved_return")
		try:
			receive_on_approval(request)
		except Exception as e:
			frappe.db.rollback(save_point="receive_approved_return")
			print(f"Asset Request {name}: not taken back ({e}); use Take back on the Employee profile.")
