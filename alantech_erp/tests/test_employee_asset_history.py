# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee profile > Assets: past requests and returned assets (setup/employee_asset_history.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_employee_asset_history

Own employee, assets and requests, written to the database without the masters behind them; rolled back.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from alantech_erp.setup import employee_asset_history as history

P = "_T-EAH"
EMPLOYEE = f"{P}-EMP"
USER = "eah-employee@example.com"
OTHER = "eah-other@example.com"


def raw(doctype, name, **values):
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.name = name
	doc.db_insert()
	return doc


class TestEmployeeAssetHistory(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("asset_history")
		self.addCleanup(frappe.db.rollback, save_point="asset_history")
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_value("Company", {})
		for user in (USER, OTHER):
			raw("User", user, email=user, first_name=user.split("@")[0], enabled=1, user_type="System User", full_name=user)
		raw("Employee", EMPLOYEE, employee=EMPLOYEE, employee_name="Asset Tester", first_name="Asset Tester",
			company=self.company, status="Active", user_id=USER, date_of_joining="2020-01-01")
		for key, qty in (("NOW", 1), ("OLD", 1), ("GROUP", 5)):
			raw("Asset", f"{P}-{key}", asset_name=key.title(), company=self.company, docstatus=1, status="Submitted",
				asset_quantity=qty, custodian=EMPLOYEE if key == "NOW" else None)

	def request(self, name, **values):
		values = {"request_type": "Issue", "status": "Approved", "docstatus": 1, "asset_category": "Laptop", **values}
		return raw("Asset Request", f"{P}-{name}", employee=EMPLOYEE, employee_name="Asset Tester", company=self.company, **values)

	def movement(self, name, asset, days, reference=(None, None), **item):
		raw("Asset Movement", f"{P}-{name}", company=self.company, docstatus=1, transaction_date=add_to_date(now_datetime(), days=-days),
			purpose="Issue" if item.get("to_employee") else "Receipt", reference_doctype=reference[0], reference_name=reference[1])
		raw("Asset Movement Item", f"{P}-{name}-1", parent=f"{P}-{name}", parenttype="Asset Movement", parentfield="assets",
			asset=f"{P}-{asset}", docstatus=1, idx=1, **item)

	def handover(self, name, kind, asset, qty, days, **values):
		raw("Employee Asset Handover", f"{P}-{name}", transaction_type=kind, employee=EMPLOYEE, company=self.company, docstatus=1,
			transaction_date=add_to_date(now_datetime(), days=-days), **values)
		raw("Employee Asset Handover Item", f"{P}-{name}-1", parent=f"{P}-{name}", parenttype="Employee Asset Handover",
			parentfield="items", asset=f"{P}-{asset}", qty=qty, condition="Good" if kind == "Receipt" else None, docstatus=1, idx=1)

	def states(self):
		return {r["name"].removeprefix(f"{P}-"): r for r in history.get_asset_history(EMPLOYEE)["requests"]}

	def test_requests_by_state(self):
		self.request("OPEN", status="Open", docstatus=0)
		self.request("WAITING")
		self.request("GIVEN")
		self.movement("MV", "NOW", 5, ("Asset Request", f"{P}-GIVEN"), to_employee=EMPLOYEE)
		cancelled = self.request("CANCELLED", docstatus=2)  # approved, then cancelled: the Status stays Approved
		frappe.db.set_value("Asset Request", cancelled.name, "modified_by", OTHER, update_modified=False)
		withdrawn = self.request("WITHDRAWN", status="Cancelled", docstatus=2)
		frappe.db.set_value("Asset Request", withdrawn.name, "modified_by", USER, update_modified=False)
		states = self.states()
		self.assertEqual({k: v["state"] for k, v in states.items()},
			{"GIVEN": "Handed Over", "CANCELLED": "Cancelled", "WITHDRAWN": "Withdrawn"})  # the others: HRMS lists them
		self.assertEqual([a["asset"] for a in states["GIVEN"]["assets"]], [f"{P}-NOW"])

	def test_returned_assets(self):
		self.handover("ISSUE", "Issue", "GROUP", 3, 40)
		self.handover("BACK", "Receipt", "GROUP", 2, 10)
		self.movement("OUT", "OLD", 30, to_employee=EMPLOYEE)
		self.handover("BACK2", "Receipt", "OLD", 1, 5)
		self.movement("IN", "OLD", 5, ("Employee Asset Handover", f"{P}-BACK2"), from_employee=EMPLOYEE)
		data = history.get_asset_history(EMPLOYEE)
		rows = [(r["asset"].removeprefix(f"{P}-"), r["qty"], r["document"].removeprefix(f"{P}-"), bool(r["issued_on"])) for r in data["returned"]]
		self.assertEqual(rows, [("OLD", 1, "BACK2", True), ("GROUP", 2, "BACK", True)])  # once each, latest first
		self.assertEqual({a["asset"].removeprefix(f"{P}-") for a in data["held"]}, {"NOW", "GROUP"})

	def test_only_who_may_read_the_employee(self):
		frappe.set_user(OTHER)
		self.assertRaises(frappe.PermissionError, history.get_asset_history, EMPLOYEE)

	def test_hr_raises_the_return(self):
		with patch.object(history, "_is_hr", return_value=False):
			self.assertRaises(frappe.PermissionError, history.create_return_request, EMPLOYEE, f"{P}-NOW")
		name = history.create_return_request(EMPLOYEE, f"{P}-NOW", "Leaving")
		self.assertEqual(frappe.db.get_value("Asset Request", name, ["request_type", "status", "asset"]), ("Return", "Open", f"{P}-NOW"))
		self.assertEqual([a["open_return"] for a in history.get_asset_history(EMPLOYEE)["held"]], [name])
		self.assertRaises(frappe.ValidationError, history.create_return_request, EMPLOYEE, f"{P}-OLD")  # not held
