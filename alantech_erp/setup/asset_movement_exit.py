"""No asset Issue to a Left / relieved employee, whichever document makes it (ClickUp 14yr2e595dm).

Before this, the Employee Asset Handover refused an Issue to a Left employee, but HRMS's Asset Request
(Issue) approval made its Asset Movement directly, so a Left employee could still be assigned an asset.
Now:
- Asset Request (Issue): refused on save, so it cannot be raised or approved for a Left employee
  (employee_profile_assets.AlantechAssetRequest.validate).
- Asset Movement (purpose Issue, any item with To Employee): refused on validate, whatever made it
  (doc_events, hooks.py).
The rule itself lives in employee_asset_handover.check_can_receive_asset.
A Receipt (return) of a Left employee's asset is never refused here: it is received, and a damaged one
goes to Asset Repair (setup/asset_request_return.py, alantech/doctype/employee_asset_handover).
"""

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import check_can_receive_asset
from alantech_erp.setup.asset_notify import notify_movement
from alantech_erp.setup.issue_payroll_check import check_payroll_completed


def validate(doc, method=None):
	if doc.purpose != "Issue":
		return
	checked = set()
	for row in doc.get("assets") or []:
		employee = row.get("to_employee")
		if employee and employee not in checked:
			checked.add(employee)
			check_can_receive_asset(employee, doc.transaction_date)
			# the handover's rule; an approved request and Assign asset on the profile went around it
			check_payroll_completed(employee, doc.transaction_date)


def on_submit(doc, method=None):
	"""Assign asset on the employee profile: nothing else tells the employee"""
	if doc.purpose == "Issue" and not doc.reference_doctype:
		notify_movement(doc)
