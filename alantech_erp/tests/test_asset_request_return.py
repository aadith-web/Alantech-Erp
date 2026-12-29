# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Return requests: HR inspects the asset before approving, and the return is received with an
Employee Asset Handover (ClickUp 14yr2e58th7).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_asset_request_return

Unit: the Asset Inspection fields on Asset Request; drop_received_returns.
Integration, with a free single asset of the site and an active employee of its company (skipped
when there is none): the asset is first issued with a handover, then the employee's return request
is approved, which takes it back at once with a submitted Receipt handover (ClickUp 14yr2e58tav).
Approval without a Condition / without Damage Details is refused;
Inspected By / Date default; an employee cannot fill the inspection; Create gives a Receipt handover
with the inspection carried over; a Damaged return makes the Asset Repair, puts the asset Out of
Order and blocks re-issue; Damaged cannot be received as Good; one handover per request; an Issue
request still makes an Asset Movement.
Data: each test runs in a savepoint that is rolled back.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_to_date, now_datetime, nowdate

from alantech_erp.setup import asset_request_return as arr
from alantech_erp.setup.asset_request_return import (
	AssetConditionMissingError,
	DamagedReceivedAsGoodError,
	ReturnAlreadyReceivedError,
	drop_received_returns,
	make_asset_movement,
)

HANDOVER = "Employee Asset Handover"


class UnitTestReturnInspectionFields(UnitTestCase):
	def test_inspection_fields_on_asset_request(self):
		meta = frappe.get_meta("Asset Request")
		condition = meta.get_field("alt_condition")
		self.assertEqual((condition.fieldtype, condition.options.split("\n")), ("Select", ["", "Good", "Damaged"]))
		self.assertIn("Approved", condition.mandatory_depends_on)
		self.assertIn("Damaged", meta.get_field("alt_damage_details").mandatory_depends_on)
		for field in ("alt_inspected_by", "alt_inspection_date", "alt_inspection_remarks"):
			self.assertTrue(meta.has_field(field), field)
		self.assertEqual(frappe.get_meta(HANDOVER).get_field("asset_request").options, "Asset Request")

	def test_drop_received_returns_keeps_others(self):
		private = {"asset_requests": [
			{"name": "R1", "request_type": "Return", "status": "Approved"},
			{"name": "R2", "request_type": "Return", "status": "Approved"},
			{"name": "R3", "request_type": "Return", "status": "Open"},
			{"name": "I1", "request_type": "Issue", "status": "Approved"},
		]}
		with patch.object(arr.frappe, "get_all", return_value=["R1"]):
			names = [r["name"] for r in drop_received_returns(private)["asset_requests"]]
		self.assertEqual(names, ["R2", "R3", "I1"])

	def test_drop_received_returns_without_requests(self):
		self.assertEqual(drop_received_returns({"asset_requests": []}), {"asset_requests": []})


class IntegrationTestReturnRequest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		assets = frappe.get_all("Asset", filters={"docstatus": 1, "custodian": ["is", "not set"], "asset_quantity": ["<=", 1],
			"status": ["not in", ("Sold", "Scrapped", "Out of Order")], "location": ["is", "set"]},
			fields=["name", "asset_name", "company", "location", "asset_category"], limit=1)
		if not assets:
			raise cls.skipTest(cls, "Need a free submitted single asset with a location")
		cls.asset = assets[0]
		employees = frappe.get_all("Employee", filters={"status": "Active", "company": cls.asset.company}, pluck="name",
			order_by="creation", limit=2)
		if not employees:
			raise cls.skipTest(cls, "Need an active employee of the asset's company")
		cls.employee = employees[0]
		cls.other_employee = employees[1] if len(employees) > 1 else None

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("return_request")
		self.addCleanup(frappe.db.rollback, save_point="return_request")
		# the employee holds the asset: issued with a handover a minute ago
		frappe.get_doc({"doctype": HANDOVER, "transaction_type": "Issue", "transaction_date": add_to_date(now_datetime(), minutes=-1),
			"employee": self.employee, "items": [{"asset": self.asset.name, "qty": 1}]}).insert().submit()
		self.assertEqual(frappe.db.get_value("Asset", self.asset.name, "custodian"), self.employee)

	def request(self, **values):
		doc = frappe.get_doc({"doctype": "Asset Request", "request_type": "Return", "employee": self.employee,
			"company": self.asset.company, "asset": self.asset.name, "reason": "Leaving the project", **values})
		return doc.insert()

	def approve(self, condition=None, details=None):
		doc = self.request()
		doc.status = "Approved"
		doc.alt_condition = condition
		doc.alt_damage_details = details
		doc.save()
		doc.submit()
		return doc

	def receive(self, request):
		"""The Receipt handover the approval made and submitted."""
		name = arr.get_handover(request.name, submitted_only=True)
		self.assertTrue(name, "approving the return should take the asset back")
		return frappe.get_doc(HANDOVER, name)

	def test_approve_without_condition_refused(self):
		doc = self.request()
		doc.status = "Approved"
		with self.assertRaises(AssetConditionMissingError):
			doc.save()

	def test_damaged_without_details_refused(self):
		with self.assertRaises(AssetConditionMissingError):
			self.approve("Damaged")

	def test_inspected_by_and_date_default(self):
		doc = self.approve("Good")
		self.assertEqual((doc.alt_inspected_by, str(doc.alt_inspection_date)), ("Administrator", nowdate()))

	def test_employee_cannot_fill_inspection(self):
		with patch.object(arr, "can_inspect", return_value=False):
			doc = self.request(alt_condition="Damaged", alt_damage_details="Cracked screen")
		self.assertFalse(doc.alt_condition)
		self.assertFalse(doc.alt_damage_details)

	def test_good_return_received_with_handover(self):
		request = self.approve("Good")
		handover = self.receive(request)
		self.assertEqual((handover.transaction_type, handover.employee, handover.asset_request, handover.inspection_required),
			("Receipt", self.employee, request.name, 1))
		self.assertEqual((handover.items[0].asset, handover.items[0].condition, handover.items[0].return_location),
			(self.asset.name, "Good", self.asset.location))
		self.assertTrue(handover.asset_movement)
		self.assertFalse(frappe.db.get_value("Asset", self.asset.name, "custodian"))
		self.assertFalse(handover.items[0].asset_repair)
		# Create on the request opens that handover
		self.assertEqual(make_asset_movement(request.name).name, handover.name)

	def test_approval_takes_asset_off_employee_list(self):
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import get_assets_held

		self.assertIn(self.asset.name, [a.asset for a in get_assets_held(self.employee)])
		self.approve("Good")
		self.assertNotIn(self.asset.name, [a.asset for a in get_assets_held(self.employee)])

	def test_request_cancel_needs_handover_cancel_first(self):
		request = self.approve("Damaged", "Cracked screen")
		handover = self.receive(request)
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel .* first"):
			request.cancel()
		handover.cancel()
		# the asset is with the employee again
		self.assertEqual(frappe.db.get_value("Asset", self.asset.name, "custodian"), self.employee)
		request.reload()
		request.cancel()
		self.assertFalse(self.repairs(request.name))
		self.assertNotEqual(frappe.db.get_value("Asset", self.asset.name, "status"), "Out of Order")

	def repairs(self, request):
		return frappe.get_all("Asset Repair", filters={"asset": self.asset.name, "docstatus": ["!=", 2],
			"alt_asset_request": request}, pluck="name")

	def test_damaged_approval_opens_repair_at_once(self):
		request = self.approve("Damaged", "Cracked screen")
		repairs = self.repairs(request.name)
		self.assertEqual(len(repairs), 1)
		repair = frappe.get_doc("Asset Repair", repairs[0])
		self.assertEqual((repair.alt_responsible_employee, repair.repair_status, repair.docstatus),
			(self.employee, "Pending", 0))
		self.assertIn("Cracked screen", repair.description)
		# Out of Order, and taken back from the employee
		status, custodian = frappe.db.get_value("Asset", self.asset.name, ["status", "custodian"])
		self.assertEqual((status, custodian or None), ("Out of Order", None))

	def test_good_approval_opens_no_repair(self):
		request = self.approve("Good")
		self.assertFalse(self.repairs(request.name))

	def test_cancel_handover_keeps_request_repair(self):
		request = self.approve("Damaged", "Cracked screen")
		handover = self.receive(request)
		repair = handover.items[0].asset_repair
		handover.cancel()
		self.assertTrue(frappe.db.exists("Asset Repair", repair))
		self.assertFalse(frappe.db.get_value("Asset Repair", repair, "alt_employee_asset_handover"))

	def test_damaged_return_makes_repair_and_blocks_reissue(self):
		request = self.approve("Damaged", "Cracked screen")
		handover = self.receive(request)
		row = handover.items[0]
		self.assertEqual((row.condition, row.issue_description), ("Damaged", "Cracked screen"))
		self.assertEqual((handover.inspected_by, str(handover.inspection_date)), ("Administrator", nowdate()))
		# the handover links the repair the approval opened: one repair, not two
		self.assertEqual(self.repairs(request.name), [row.asset_repair])
		repair = frappe.get_doc("Asset Repair", row.asset_repair)
		self.assertEqual((repair.alt_responsible_employee, repair.repair_status, repair.alt_employee_asset_handover),
			(self.employee, "Pending", handover.name))
		self.assertEqual(frappe.db.get_value("Asset", self.asset.name, "status"), "Out of Order")
		reissue = frappe.get_doc({"doctype": HANDOVER, "transaction_type": "Issue", "transaction_date": now_datetime(),
			"employee": self.other_employee or self.employee, "items": [{"asset": self.asset.name, "qty": 1}]})
		with self.assertRaisesRegex(frappe.ValidationError, "Out of Order"):
			reissue.insert()

	def listed_for_issue(self):
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import asset_query

		rows = asset_query(doctype="Asset", txt=self.asset.name, searchfield="name", start=0, page_len=50,
			filters={"transaction_type": "Issue", "company": self.asset.company})
		return self.asset.name in [r[0] for r in rows]

	def issue_to_other(self):
		return frappe.get_doc({"doctype": HANDOVER, "transaction_type": "Issue", "transaction_date": add_to_date(now_datetime(), minutes=1),
			"employee": self.other_employee or self.employee, "items": [{"asset": self.asset.name, "qty": 1}]}).insert()

	def test_listed_again_only_when_repair_completed(self):
		from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty

		request = self.approve("Damaged", "Cracked screen")
		handover = self.receive(request)
		repair = frappe.get_doc("Asset Repair", handover.items[0].asset_repair)
		self.assertFalse(self.listed_for_issue())  # Pending

		repair.repair_status = "Cancelled"
		repair.save()
		# ERPNext no longer counts it Out of Order, but the repair was not done
		self.assertNotEqual(frappe.db.get_value("Asset", self.asset.name, "status"), "Out of Order")
		self.assertFalse(self.listed_for_issue())
		self.assertEqual(available_qty(self.asset.name), 0)
		with self.assertRaisesRegex(frappe.ValidationError, "once its Asset Repair .* is Completed"):
			self.issue_to_other()

		repair.repair_status = "Completed"
		repair.completion_date = add_to_date(now_datetime(), minutes=1)
		repair.save()
		self.assertTrue(self.listed_for_issue())
		self.assertEqual(available_qty(self.asset.name), 1)
		self.issue_to_other()

	def test_damaged_cannot_be_received_as_good(self):
		request = self.approve("Damaged", "Cracked screen")
		self.receive(request).cancel()  # undone, then received again by hand
		handover = arr.build_handover(request)
		handover.items[0].condition = "Good"
		with self.assertRaises(DamagedReceivedAsGoodError):
			handover.insert()

	def test_one_handover_per_request(self):
		request = self.approve("Good")
		self.receive(request).cancel()  # undone: the employee holds the asset again
		first = arr.build_handover(request).insert()
		self.assertEqual(make_asset_movement(request.name).name, first.name)  # Create opens it
		with self.assertRaises(ReturnAlreadyReceivedError):
			arr.build_handover(request).insert()

	def test_issue_request_still_makes_asset_movement(self):
		doc = frappe.get_doc({"doctype": "Asset Request", "request_type": "Issue", "employee": self.employee,
			"company": self.asset.company, "asset_category": self.asset.asset_category, "reason": "New joiner"}).insert()
		doc.status = "Approved"
		doc.save()
		doc.submit()
		# made by the approval when the asset is known (setup/asset_request_issue.py), else by HRMS's Create
		self.assertEqual(make_asset_movement(doc.name).doctype, "Asset Movement")
