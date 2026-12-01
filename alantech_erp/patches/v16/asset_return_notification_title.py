"""HR's notifications for return requests made before the fix kept HRMS's title "<employee> raised
an asset request" (ClickUp 14yr2e58t39): the Title, which the bell and the list show, now says
"raised an asset return request", as new ones do (setup/employee_profile_assets.py)."""

import frappe

from alantech_erp.setup.employee_profile_assets import return_wording


def execute():
	requests = frappe.get_all("Asset Request", filters={"request_type": "Return"}, fields=["name", "employee_name"])
	for request in requests:
		old, new = return_wording(request.employee_name)
		for field in ("title", "subject"):
			frappe.db.set_value(
				"Notification Log",
				{"document_type": "Asset Request", "document_name": request.name, field: old},
				field,
				new,
				update_modified=False,
			)
