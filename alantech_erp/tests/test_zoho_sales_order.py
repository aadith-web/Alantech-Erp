# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales Order as Zoho CRM's (setup/zoho_sales_order.py, sales/order_status.py); hidden CRM fields. Rolled back."""

from types import SimpleNamespace

import frappe
from erpnext.selling.doctype.quotation.quotation import make_sales_order
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.sales import order_status
from alantech_erp.setup import zoho_crm_fields as crm
from alantech_erp.tests.test_quotation_approval import TestQuotationApproval as Data


class TestZohoSalesOrder(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		Data.prepare_data(cls)

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("zoho_order")
		self.addCleanup(frappe.db.rollback, save_point="zoho_order")

	def order(self, **values):
		doc = frappe.get_doc({"doctype": "Sales Order", "customer": self.customer, "company": self.company, "currency": self.currency,
			"conversion_rate": 1, "order_type": "Project Sales Order", "delivery_date": add_days(nowdate(), 5), "transaction_date": nowdate(),
			"items": [{"item_code": "TEST-QA-ITEM", "qty": 2, "rate": 100, "delivery_date": add_days(nowdate(), 5)}], **values})
		return doc.insert()

	def status(self, doc):
		return frappe.db.get_value("Sales Order", doc.name, "alt_order_status")

	def test_without_a_quotation(self):
		doc = self.order()
		self.assertEqual((doc.alt_subject, doc.alt_carrier, doc.alt_order_status, doc.alt_quotation), ("Offer for TEST-QA-ITEM", "Air Freight", "Created", None))

	def test_from_its_quotation(self):
		quotation = frappe.get_doc({"doctype": "Quotation", "quotation_to": "Customer", "party_name": self.customer, "company": self.company,
			"currency": self.currency, "conversion_rate": 1, "valid_till": add_days(nowdate(), 9), "alt_subject": "Membranes", "alt_carrier": "DHL",
			"items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "price_list_rate": 100, "discount_percentage": 10}]}).insert()
		frappe.db.set_value("Quotation", quotation.name, {"docstatus": 1, "workflow_state": "Client Approved", "status": "Open"})
		frappe.db.set_value("Quotation Item", {"parent": quotation.name}, "docstatus", 1)
		doc = make_sales_order(quotation.name)
		doc.update({"order_type": "Project Sales Order", "delivery_date": add_days(nowdate(), 5)})
		doc.items[0].delivery_date = doc.delivery_date
		doc.insert()
		self.assertEqual((doc.alt_quotation, doc.alt_subject, doc.alt_carrier), (quotation.name, "Membranes", "DHL"))
		self.assertEqual((doc.items[0].price_list_rate, doc.items[0].discount_percentage, doc.items[0].rate, doc.total), (100, 10, 90, 90))

	def test_status(self):
		doc = self.order(po_no="LPO-1", po_date=nowdate(), alt_lpo_attachment="/files/lpo.pdf")
		doc.submit()
		self.assertEqual(self.status(doc), "Approved")
		delivery = SimpleNamespace(items=[frappe._dict(against_sales_order=doc.name), frappe._dict()])
		for delivered, status in ((100, "Delivered"), (50, "Approved")):
			frappe.db.set_value("Sales Order", doc.name, "per_delivered", delivered)
			order_status.delivery_changed(delivery)
			self.assertEqual(self.status(doc), status)
		doc.reload()
		doc.cancel()
		self.assertEqual(self.status(doc), "Cancelled")

	def test_layouts_do_not_block_customize_form(self):
		for doctype in ("Sales Order", "Sales Order Item", "Lead", "Customer", "Opportunity"):
			hidden = [df.fieldname for df in frappe.get_meta(doctype).fields if df.hidden and df.reqd and not df.default]
			self.assertFalse([f for f in hidden if f not in ("naming_series", "notes")], doctype)

	def test_crm_fields(self):
		for doctype, fields in crm.HIDDEN.items():
			meta = frappe.get_meta(doctype)
			self.assertFalse([f for f in fields if meta.get_field(f) and not meta.get_field(f).hidden], doctype)
			names = [df.fieldname for df in meta.fields]
			if doctype not in ("Customer", "Lead"):  # Lead: in the section Marketing (setup/lead_form_layout.py)
				self.assertLess(names.index("utm_source"), names.index("utm_analytics_section"), doctype)
