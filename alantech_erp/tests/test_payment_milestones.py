# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import payment_milestones as pm


def quotation(*portions):
	doc = frappe.new_doc("Quotation")
	doc.update({"payment_terms_template": pm.NAME, "transaction_date": "2026-01-10", "grand_total": 1000, "base_grand_total": 1000})
	for (term, days), portion in zip(pm.MILESTONES, portions):
		doc.append(
			"payment_schedule",
			{"payment_term": term, "invoice_portion": portion, "due_date": frappe.utils.add_days("2026-01-10", days)},
		)
	return doc


class TestPaymentMilestones(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_template_lists_the_seven_without_percentages(self):
		doc = frappe.get_doc(pm.TEMPLATE, pm.NAME)
		self.assertEqual([r.payment_term for r in doc.terms], [m[0] for m in pm.MILESTONES])
		self.assertEqual(sum(r.invoice_portion for r in doc.terms), 0)
		doc.save()

	def test_other_templates_still_need_100(self):
		doc = frappe.get_doc(
			{"doctype": pm.TEMPLATE, "template_name": "TEST-PM", "terms": [{"payment_term": "Advance", "invoice_portion": 50, "due_date_based_on": pm.DAYS}]}
		)
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_100_together_and_unused_ones_go(self):
		doc = quotation(30, 0, 60, 0, 0, 0, 10)
		pm.before_validate(doc)
		self.assertEqual([(r.payment_term, r.invoice_portion) for r in doc.payment_schedule], [("Advance", 30), ("Before Delivery", 60), ("Retention", 10)])
		self.assertEqual([r.idx for r in doc.payment_schedule], [1, 2, 3])
		for portions in ((30, 0, 60), (0, 0, 0), (60, 60)):
			self.assertRaises(frappe.ValidationError, pm.before_validate, quotation(*portions))

	def test_sales_order_takes_them_from_the_quotation(self):
		order = frappe.new_doc("Sales Order")
		order.update({"transaction_date": "2026-01-20", "grand_total": 500, "base_grand_total": 500})
		pm.after_mapping(order, None, quotation(40, 60))
		self.assertEqual(order.payment_terms_template, pm.NAME)
		self.assertEqual([(r.invoice_portion, r.payment_amount, str(r.due_date)) for r in order.payment_schedule], [(40, 200, "2026-01-20"), (60, 300, "2026-01-27")])
