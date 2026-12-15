"""Data for the Playwright UI tests of ClickUp 14yr2e595ga (apps/alantech_erp/ui_tests/test_14yr2e595ga_ui.py).

Not a unittest module (no test_ prefix): the UI test calls these through bench execute, and every call
commits, because the browser only sees committed data.

- setup(): a UI user TEST-P11 (p11.ui.hr@example.com: HR Manager, HR User, Stock Manager) and the
  site's data the tests use: an employee whose payroll is completed (payroll fields + Salary Structure
  Assignment, no relieving date, no salary slip this month), one whose payroll is not completed, a free
  single asset (asset2: a second one, for the Left employee's Issue), and a uniform item. Returns them as JSON (printed).
- leave_a_year_ago(employee): status Left, Relieving Date a year ago (originals kept for teardown).
- teardown(): cancels and deletes what the UI made since setup (Asset Salary Deduction + its Additional
  Salary, Employee Asset Handover + its Asset Movement), restores the employee and deletes the user.
"""

import json

import frappe
from frappe.utils import add_years, now_datetime, nowdate

USER = "p11.ui.hr@example.com"
PASSWORD = "P11-ui-Test#2026"
ROLES = ("HR Manager", "HR User", "Stock Manager")
STATE_KEY = "alt_ui_14yr2e595ga"


def _state():
	return json.loads(frappe.cache.get_value(STATE_KEY) or "{}")


def _save_state(state):
	frappe.cache.set_value(STATE_KEY, json.dumps(state, default=str))


def setup():
	from alantech_erp.setup.issue_payroll_check import payroll_problems

	frappe.set_user("Administrator")
	teardown(quiet=True)  # a crashed earlier run
	started = str(now_datetime())

	if not frappe.db.exists("User", USER):
		user = frappe.get_doc({"doctype": "User", "email": USER, "first_name": "P11 UI HR", "send_welcome_email": 0,
		                       "user_type": "System User", "new_password": PASSWORD})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	user = frappe.get_doc("User", USER)
	user.add_roles(*ROLES)

	asset = frappe.get_all("Asset", filters={"docstatus": 1, "custodian": ["is", "not set"], "asset_quantity": ["<=", 1],
	                                         "status": ["not in", ("Sold", "Scrapped", "Out of Order")]},
	                       fields=["name", "company", "location"], order_by="creation", limit=2)
	if len(asset) < 2:
		frappe.throw("Need two free single assets on the site")
	asset, asset2 = asset

	employees = frappe.get_all("Employee", filters={"status": "Active", "company": asset.company,
	                                                "relieving_date": ["is", "not set"]},
	                           fields=["name", "employee_name"], order_by="creation")
	ok = blocked = None
	for e in employees:
		problems = payroll_problems(e.name)
		if not problems and not ok and not frappe.db.exists(
				"Salary Slip", {"employee": e.name, "docstatus": 1, "end_date": [">=", nowdate()]}):
			ok = e
		elif problems and not blocked:
			blocked = e
	if not (ok and blocked):
		frappe.throw("Need an employee with completed payroll and one without")

	settings = frappe.get_single("Uniform Issue Settings")
	item = frappe.db.get_value("Item", {"item_group": settings.uniform_item_group, "disabled": 0, "is_stock_item": 1})

	state = {"started": started, "company": asset.company, "asset": asset.name, "asset2": asset2.name, "asset_location": asset.location, "ok": ok.name,
	         "ok_name": ok.employee_name, "blocked": blocked.name, "blocked_name": blocked.employee_name,
	         "uniform_item": item, "user": USER, "password": PASSWORD,
	         "ok_original": frappe.db.get_value("Employee", ok.name, ["status", "relieving_date"], as_dict=True)}
	_save_state(state)
	frappe.db.commit()
	print(json.dumps(state, default=str))


def leave_a_year_ago(employee):
	frappe.db.set_value("Employee", employee, {"status": "Left", "relieving_date": add_years(nowdate(), -1)})
	frappe.db.commit()
	print(json.dumps({"relieving_date": str(add_years(nowdate(), -1))}))


def check_deduction(name):
	"""What the UI test asserts on the backend: the deduction's Additional Salary."""
	doc = frappe.get_doc("Asset Salary Deduction", name)
	salary = frappe.db.get_value("Additional Salary", doc.additional_salary,
	                             ["name", "docstatus", "payroll_date", "salary_component", "amount"], as_dict=True)
	print(json.dumps({"docstatus": doc.docstatus, "payroll_date": str(doc.payroll_date),
	                  "additional_salary": salary}, default=str))


def teardown(quiet=False):
	frappe.set_user("Administrator")
	state = _state()
	if state:
		since = state["started"]
		for name in frappe.get_all("Asset Salary Deduction", filters={"asset": state["asset"], "creation": [">=", since]},
		                           pluck="name"):
			doc = frappe.get_doc("Asset Salary Deduction", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				doc.cancel()
			salary = doc.additional_salary
			frappe.delete_doc("Asset Salary Deduction", name, ignore_permissions=True, force=True)
			if salary:
				frappe.delete_doc("Additional Salary", salary, ignore_permissions=True, force=True)
		handovers = frappe.get_all("Employee Asset Handover", filters={"creation": [">=", since]},
		                           fields=["name", "docstatus", "asset_movement"], order_by="creation desc")
		for h in handovers:
			doc = frappe.get_doc("Employee Asset Handover", h.name)
			if not any(r.asset in (state["asset"], state.get("asset2")) for r in doc.items):
				continue
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				doc.cancel()
			movement = doc.asset_movement
			frappe.delete_doc("Employee Asset Handover", doc.name, ignore_permissions=True, force=True)
			if movement:
				frappe.delete_doc("Asset Movement", movement, ignore_permissions=True, force=True)
		original = state.get("ok_original") or {}
		frappe.db.set_value("Employee", state["ok"], {"status": original.get("status") or "Active",
		                                              "relieving_date": original.get("relieving_date")})
		frappe.cache.delete_value(STATE_KEY)
	if frappe.db.exists("User", USER):
		frappe.delete_doc("User", USER, ignore_permissions=True, force=True)
	frappe.db.commit()
	if not quiet:
		print(json.dumps({"teardown": "done"}))
