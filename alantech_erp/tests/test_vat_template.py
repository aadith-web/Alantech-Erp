# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales tax template VAT 5% (setup/vat_template.py)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.setup.vat_template import TEMPLATE, TITLE, execute


class TestVatTemplate(IntegrationTestCase):
	def setUp(self):
		execute()
		self.company = frappe.get_all("Company", filters={"is_group": 0}, pluck="name", limit=1)[0]
		self.name = frappe.db.get_value(TEMPLATE, {"title": TITLE, "company": self.company})

	def tearDown(self):
		frappe.db.rollback()

	def test_template(self):
		doc = frappe.get_doc(TEMPLATE, self.name)
		self.assertEqual((doc.is_default, doc.tax_category or None), (0, None))
		self.assertEqual([(t.charge_type, t.rate) for t in doc.taxes], [("On Net Total", 5)])
		account = frappe.get_doc("Account", doc.taxes[0].account_head)
		self.assertEqual((account.account_type, account.root_type, account.is_group), ("Tax", "Liability", 0))

	def test_made_once(self):
		execute()
		self.assertEqual(frappe.db.count(TEMPLATE, {"title": TITLE, "company": self.company}), 1)
		frappe.delete_doc(TEMPLATE, self.name)
		execute()  # deleted on the site: not made again
		self.assertFalse(frappe.db.exists(TEMPLATE, {"title": TITLE, "company": self.company}))

	def test_five_percent_on_a_quotation(self):
		from erpnext.controllers.accounts_controller import get_taxes_and_charges

		from alantech_erp.tests.test_quotation_approval import TestQuotationApproval

		TestQuotationApproval.prepare_data(TestQuotationApproval)
		doc = frappe.get_doc({
			"doctype": "Quotation", "quotation_to": "Customer", "party_name": TestQuotationApproval.customer,
			"company": TestQuotationApproval.company, "currency": TestQuotationApproval.currency, "conversion_rate": 1,
			"transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			"items": [{"item_code": "TEST-QA-ITEM", "qty": 2, "rate": 500}],
		})
		doc.insert()
		self.assertEqual(doc.grand_total, 1000)  # not added by itself
		doc.taxes_and_charges = self.name
		doc.set("taxes", get_taxes_and_charges(TEMPLATE, self.name))
		doc.save()
		self.assertEqual((doc.total_taxes_and_charges, doc.grand_total), (50, 1050))
