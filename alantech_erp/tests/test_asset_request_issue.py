# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Approving a request for an asset hands it over (setup/asset_request_issue.py). Own data, rolled back."""

import frappe
from frappe.tests import IntegrationTestCase
from hrms.hr.page.employee_profile.employee_profile import get_asset_requests, get_assets

from alantech_erp.setup import asset_request_issue as issue
from alantech_erp.setup.asset_request_return import HANDOVER, drop_received_returns, review_request
from alantech_erp.setup.employee_asset_history import get_asset_history
from alantech_erp.setup.employee_profile_assets import add_grouped_assets
from alantech_erp.tests.test_employee_asset_history import raw

P = "_T-ARI"
EMPLOYEE, CATEGORY, HR = f"{P}-EMP", f"{P} Laptop", "ari-hr@example.com"


class TestAssetRequestIssue(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("asset_issue")
		self.addCleanup(frappe.db.rollback, save_point="asset_issue")
		self.addCleanup(frappe.set_user, "Administrator")
		self.company = frappe.db.get_value("Company", {})
		raw("Asset Category", CATEGORY, asset_category_name=CATEGORY)
		raw("Location", f"{P} Store", location_name=f"{P} Store")
		raw("Employee", EMPLOYEE, employee=EMPLOYEE, employee_name="Asset Tester", first_name="Asset Tester",
			company=self.company, status="Active", date_of_joining="2020-01-01")

	def asset(self, key, qty=1, **values):
		return raw("Asset", f"{P}-{key}", **{"asset_name": key, "company": self.company, "docstatus": 1, "status": "Submitted",
			"asset_quantity": qty, "asset_category": CATEGORY, "location": f"{P} Store", **values}).name

	def request(self):
		return frappe.get_doc({"doctype": "Asset Request", "request_type": "Issue", "employee": EMPLOYEE,
			"company": self.company, "asset_category": CATEGORY, "reason": "New joiner"}).insert()

	def approve(self, doc, **values):
		doc.update({"status": "Approved", **values})
		doc.submit()
		return doc

	def held(self):
		return [a["name"] for a in add_grouped_assets({"assets": get_assets(EMPLOYEE)}, EMPLOYEE)["assets"]]

	def waiting(self):
		return [r["name"] for r in drop_received_returns({"asset_requests": get_asset_requests(EMPLOYEE)})["asset_requests"]]

	def test_the_only_free_asset(self):
		asset = self.asset("ONE")
		self.asset("TAKEN", custodian="somebody")
		request = self.request()
		self.assertEqual(self.held(), [])
		review_request("Asset Request", request.name, "Approved")  # from the employee profile
		self.assertEqual(self.held(), [asset])
		self.assertEqual(self.waiting(), [])
		past = get_asset_history(EMPLOYEE)["requests"][0]
		self.assertEqual((past["state"], [a["asset"] for a in past["assets"]]), ("Handed Over", [asset]))

	def test_hr_without_right_on_asset_movement(self):
		user = frappe.get_doc({"doctype": "User", "email": HR, "first_name": "HR", "send_welcome_email": 0,
			"roles": [{"role": "HR Manager"}, {"role": "HR User"}]}).insert(ignore_permissions=True)
		asset, request = self.asset("ONE"), self.request()
		frappe.set_user(user.name)
		self.approve(frappe.get_doc("Asset Request", request.name))
		frappe.set_user("Administrator")
		self.assertEqual(self.held(), [asset])

	def test_several_free_hr_chooses(self):
		self.asset("ONE")
		second = self.asset("TWO")
		request = self.request()
		with self.assertRaises(issue.AssetNotChosenError):
			self.approve(request)
		self.assertEqual(self.held(), [])
		self.approve(frappe.get_doc("Asset Request", request.name), alt_issue_asset=second)
		self.assertEqual(self.held(), [second])

	def test_asset_that_is_not_free(self):
		taken = self.asset("TAKEN", custodian="somebody")
		with self.assertRaises(frappe.ValidationError):
			self.approve(self.request(), alt_issue_asset=taken)

	def test_none_free_given_later(self):
		request = self.approve(self.request())
		self.assertEqual((self.held(), self.waiting()), ([], [request.name]))
		self.assertTrue(issue.get_state(request.name)["can_give"])
		asset = self.asset("LATE")
		issue.give_asset(request.name, asset)
		self.assertEqual((self.held(), self.waiting()), ([asset], []))
		self.asset("MORE")
		self.assertRaises(frappe.ValidationError, issue.give_asset, request.name, f"{P}-MORE")  # once only

	def test_grouped_asset(self):
		asset = self.asset("GROUP", qty=5)
		request = self.approve(self.request())
		self.assertEqual(frappe.db.get_value(HANDOVER, {"asset_request": request.name}, "docstatus"), 1)
		self.assertEqual((self.held(), self.waiting()), ([asset], []))
		self.assertFalse(frappe.db.get_value("Asset", asset, "custodian"))
		past = get_asset_history(EMPLOYEE)["requests"][0]
		self.assertEqual([a["asset"] for a in past["assets"]], [asset])
		self.assertRaises(frappe.ValidationError, frappe.get_doc("Asset Request", request.name).cancel)

	def test_state_for_hand_over(self):
		"""Hand over on the employee profile: how many are free, and the asset when it is the only one."""
		request = self.approve(self.request())  # nothing free: it waits
		state = lambda: issue.get_state(request.name)
		self.assertEqual((state()["can_give"], state()["free_count"], state()["free"]), (True, 0, None))
		asset = self.asset("ONE")
		self.assertEqual((state()["free_count"], state()["free"], state()["employee"]), (1, asset, EMPLOYEE))
		self.asset("TWO")
		self.assertEqual((state()["free_count"], state()["free"]), (2, None))
		issue.give_asset(request.name, asset)
		self.assertEqual((state()["can_give"], state()["done"][0]), (False, "Asset Movement"))

	def test_rejected(self):
		self.asset("ONE")
		doc = self.request()
		doc.update({"status": "Rejected", "rejection_reason": "No budget"})
		doc.submit()
		self.assertEqual(self.held(), [])
