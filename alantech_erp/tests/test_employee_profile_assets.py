# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee profile > Assets lists grouped holdings; return notification wording (ClickUp 14yr2e58t39).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_profile_assets

Unit: HR's notification subject for a Return / an Issue request.
Integration, with a free single asset and a free grouped asset (2 units) of the site and active
employees of their company (skipped when there are none): both are issued to one employee with a
handover; the profile lists both, the grouped one as "<name> (Qty 2)" with its Since date, also after
a profile action; the employee can raise a return for the grouped asset, a second open one is refused,
an employee who holds none is refused; the handover made from the approved return receives Quantity 2.
Data: each test runs in a savepoint that is rolled back.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils import add_to_date, now_datetime

from alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover import available_qty
from alantech_erp.setup import employee_profile_assets as epa
from alantech_erp.setup.asset_request_return import make_asset_movement
from alantech_erp.setup.employee_profile_documents import finish_private, get_profile

HANDOVER = "Employee Asset Handover"


class UnitTestReturnNotification(UnitTestCase):
	def notification(self, request_type, subject, field="subject"):
		# Frappe's before_insert has copied the subject to the Title already
		doc = frappe.get_doc({"doctype": "Notification Log", "document_type": "Asset Request",
			"document_name": "AR-1", "subject": subject, "title": subject})
		request = frappe._dict(request_type=request_type, employee_name="Jithin George")
		with patch.object(epa.frappe.db, "get_value", return_value=request):
			epa.notification_before_insert(doc)
		return doc.get(field)

	def test_return_says_return_request(self):
		self.assertEqual(self.notification("Return", "Jithin George raised an asset request"),
			"Jithin George raised an asset return request")

	def test_return_title_shown_in_bell_and_list(self):
		self.assertEqual(self.notification("Return", "Jithin George raised an asset request", "title"),
			"Jithin George raised an asset return request")

	def test_issue_unchanged(self):
		self.assertEqual(self.notification("Issue", "Jithin George raised an asset request"),
			"Jithin George raised an asset request")

	def test_other_documents_untouched(self):
		doc = frappe.get_doc({"doctype": "Notification Log", "document_type": "Leave Application",
			"document_name": "X", "subject": "Something"})
		epa.notification_before_insert(doc)
		self.assertEqual(doc.subject, "Something")


class IntegrationTestProfileGroupedAssets(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		free = {"docstatus": 1, "custodian": ["is", "not set"], "location": ["is", "set"],
			"status": ["not in", ("Sold", "Scrapped", "Out of Order")]}
		single = frappe.get_all("Asset", filters={**free, "asset_quantity": ["<=", 1]},
			fields=["name", "asset_name", "company", "location"], limit=1)
		grouped = [g for g in frappe.get_all("Asset", filters={**free, "asset_quantity": [">", 1]},
			fields=["name", "asset_name", "company", "location"]) if available_qty(g.name) >= 2]
		grouped = [g for g in grouped if single and g.company == single[0].company]
		if not single or not grouped:
			raise cls.skipTest(cls, "Need a free single asset and a grouped asset with 2 free units, same company")
		cls.single, cls.grouped = single[0], grouped[0]
		employees = frappe.get_all("Employee", filters={"status": "Active", "company": cls.single.company},
			pluck="name", order_by="creation", limit=2)
		if len(employees) < 2:
			raise cls.skipTest(cls, "Need two active employees of the assets' company")
		cls.employee, cls.other = employees

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("profile_assets")
		self.addCleanup(frappe.db.rollback, save_point="profile_assets")
		frappe.get_doc({"doctype": HANDOVER, "transaction_type": "Issue", "transaction_date": add_to_date(now_datetime(), minutes=-1),
			"employee": self.employee, "items": [{"asset": self.single.name, "qty": 1},
			{"asset": self.grouped.name, "qty": 2}]}).insert().submit()

	def assets(self):
		return {a["name"]: a for a in get_profile(self.employee)["private"]["assets"]}

	def test_profile_lists_single_and_grouped(self):
		assets = self.assets()
		self.assertIn(self.single.name, assets)
		self.assertIn(self.grouped.name, assets)
		grouped = assets[self.grouped.name]
		self.assertEqual(grouped["qty"], 2)
		self.assertTrue(grouped["asset_name"].endswith("(Qty 2)"))
		self.assertTrue(grouped["since"])

	def test_other_employee_does_not_see_it(self):
		names = [a["name"] for a in get_profile(self.other)["private"]["assets"]]
		self.assertNotIn(self.grouped.name, names)

	def test_profile_actions_keep_grouped(self):
		private = finish_private({"assets": [], "documents": [], "asset_requests": []}, self.employee)
		self.assertIn(self.grouped.name, [a["name"] for a in private["assets"]])

	def return_request(self, employee=None):
		return frappe.get_doc({"doctype": "Asset Request", "request_type": "Return", "employee": employee or self.employee,
			"company": self.grouped.company, "asset": self.grouped.name, "reason": "Not needed"}).insert()

	def test_return_grouped_asset(self):
		request = self.return_request()
		with self.assertRaisesRegex(frappe.ValidationError, "already has an open return request"):
			self.return_request()
		request.status = "Approved"
		request.alt_condition = "Good"
		request.save()
		request.submit()
		# approval took the 2 units back with a submitted handover (ClickUp 14yr2e58tav)
		handover = make_asset_movement(request.name)
		self.assertEqual((handover.docstatus, handover.items[0].asset, handover.items[0].qty), (1, self.grouped.name, 2))
		self.assertNotIn(self.grouped.name, self.assets())

	def test_return_notification_title_on_insert(self):
		request = self.return_request()
		old, new = epa.return_wording(request.employee_name)
		log = frappe.get_doc({"doctype": "Notification Log", "type": "Alert", "for_user": "Administrator",
			"document_type": "Asset Request", "document_name": request.name, "subject": old}).insert(ignore_permissions=True)
		self.assertEqual((log.title, log.subject), (new, new))

	def test_return_refused_when_not_held(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not hold asset"):
			self.return_request(self.other)
