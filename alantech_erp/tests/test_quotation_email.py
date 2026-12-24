# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Quotation: To, subject and message of the email form for the client (sales/quotation_email.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_quotation_email
"""

from unittest.mock import patch

import frappe

from alantech_erp.sales import APPROVED, SENT_TO_CLIENT
from alantech_erp.sales import quotation_email as qe
from alantech_erp.tests import test_quotation_approval as base

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestQuotationEmail(TestCase):
	_quotation = base.TestQuotationApproval._quotation
	_pick = base.TestQuotationApproval._pick
	_approve = base.TestQuotationApproval._approve

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		base.TestQuotationApproval.prepare_data(cls)

	def setUp(self):
		# the role with Email permission on Quotation; Sales User alone has none (setup/designation_roles.py)
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.owner).add_roles("Sales Engineer")
		account = frappe._dict(name="TEST-QE")
		self.account = patch.object(qe, "outgoing_account", return_value=account)
		self.server = patch.object(qe, "check_mail_server")
		self.account.start()
		self.server.start()
		self.addCleanup(patch.stopall)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_filled_in_for_the_client(self):
		doc = self._quotation()
		frappe.set_user(self.owner)
		mail = qe.get_client_email(doc.name)
		self.assertEqual(mail["recipients"], "qa@test-qa.example")
		self.assertIn(f"#{doc.name}", mail["subject"])  # a reply is linked to the quotation by it
		self.assertIn(doc.name, mail["message"])
		self.assertNotIn("{{", mail["message"])
		self.assertNotIn("None", mail["message"])

	def test_contact_of_the_quotation_comes_first(self):
		doc = frappe._dict(contact_email=" buyer@example.com ", quotation_to="Customer", party_name=self.customer)
		self.assertEqual(qe.client_email(doc), "buyer@example.com")

	def test_wording_changed_on_the_site_is_used_and_kept(self):
		frappe.db.set_value("Email Template", qe.TEMPLATE, "subject", "Offer {{ name }}")
		qe.execute()
		doc = self._quotation()
		self.assertEqual(qe.get_client_email(doc.name)["subject"], f"Offer {doc.name}")

	def test_needs_access_to_the_quotation(self):
		doc = self._quotation()
		frappe.set_user(base._user("test-qa-nobody@example.com", ["Employee"]))
		self.assertRaises(frappe.PermissionError, qe.get_client_email, doc.name)

	def test_only_quotation_templates_are_listed(self):
		def make(name, doctype=None):
			doc = frappe.new_doc("Email Template")
			doc.name = name
			doc.update({"subject": "x", "response": "x", "reference_doctype": doctype}).insert()

		make("TEST-QE General")
		make("TEST-QE Reminder", "Quotation")
		make("TEST-QE Order", "Sales Order")
		listed = lambda doctype: [  # noqa: E731
			r[0] for r in qe.get_email_templates("Email Template", "", "name", 0, 0, {"reference_doctype": doctype})
		]
		frappe.set_user(self.owner)
		names = listed("Quotation")
		self.assertIn(qe.TEMPLATE, names)
		self.assertIn("TEST-QE Reminder", names)
		self.assertFalse({"TEST-QE General", "TEST-QE Order", "ALT Quotation Approval - Next Action"} & set(names))
		self.assertIn("TEST-QE General", listed("Purchase Order"))  # as Frappe
		self.assertIn("TEST-QE Order", listed("Sales Order"))
		self.assertNotIn("TEST-QE General", listed("Sales Order"))

	def _send(self, name, **mail):
		return qe.send_to_client(name, **{"recipients": "qa@test-qa.example", "subject": "TEST-QE", "content": "x", **mail})

	def _state(self, name):
		return tuple(frappe.db.get_value("Quotation", name, ["workflow_state", "docstatus"]))

	def test_status_changes_with_the_email(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.owner)
		seen = []
		with patch("frappe.core.doctype.communication.email.make", autospec=True) as make:
			make.side_effect = lambda **k: seen.append((k["name"], k["send_email"], self._state(doc.name)))
			self._send(doc.name)
		self.assertEqual(seen, [(doc.name, 1, (SENT_TO_CLIENT, 1))])  # submitted first: the PDF is the final one

	def test_no_email_no_status(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.owner)
		self.server.stop()
		for mail, patched in (
			({"recipients": ""}, None),
			({"send_after": "2030-01-01 10:00:00"}, None),
			({}, patch.object(qe, "check_mail_server", side_effect=frappe.ValidationError)),  # wrong password
		):
			with patched or patch.object(qe, "check_mail_server"):
				self.assertRaises(frappe.ValidationError, self._send, doc.name, **mail)
			self.assertEqual(self._state(doc.name), (APPROVED, 0))
		self.server.start()

	def test_no_outgoing_account_keeps_the_form_closed(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.owner)
		self.account.stop()
		with patch("frappe.are_emails_muted", return_value=False), patch(
			"frappe.email.doctype.email_account.email_account.EmailAccount.find_outgoing", return_value=None
		):
			self.assertRaises(frappe.ValidationError, qe.get_client_email, doc.name, 1)
			self.assertRaises(frappe.ValidationError, self._send, doc.name)
		self.account.start()
		self.assertEqual(self._state(doc.name), (APPROVED, 0))

	def test_other_ways_do_not_change_the_status(self):
		doc = self._approve(self._quotation(), self.manager)
		frappe.set_user(self.owner)
		patch.object(qe, "called_by_user", return_value=True).start()
		doc.workflow_state = SENT_TO_CLIENT  # as the list's Actions menu would set it
		self.assertRaises(frappe.ValidationError, qe.check_submit, doc)
		frappe.flags.alt_quotation_emailed = doc.name
		self.addCleanup(frappe.flags.pop, "alt_quotation_emailed", None)
		qe.check_submit(doc)

	def _check_format(self, doc, message):
		text = frappe.utils.strip_html(message)
		amount = doc.rounded_total or doc.grand_total
		for value in (doc.customer_name, doc.name, doc.in_words, frappe.utils.fmt_money(amount, currency=doc.currency)):
			self.assertTrue(value)
			self.assertIn(value, text)
		self.assertNotIn("None", text)
		self.assertNotIn("{", text)

	def test_customer_and_amount_in_digits_and_words(self):
		from frappe.email.doctype.email_template.email_template import get_email_template

		doc = self._quotation(rate=1234567)
		self._check_format(doc, qe.get_client_email(doc.name)["message"])
		# the same through "Use template"
		self._check_format(doc, get_email_template(qe.TEMPLATE, doc.as_json())["message"])

		frappe.set_user("Administrator")
		order = frappe.new_doc("Sales Order")
		order.update({"customer": self.customer, "company": self.company, "currency": self.currency, "conversion_rate": 1,
			"transaction_date": frappe.utils.nowdate(), "delivery_date": frappe.utils.nowdate(), "order_type": "Export Sales Order",
			"po_no": "TEST-LPO", "items": [{"item_code": "TEST-QA-ITEM", "qty": 1, "rate": 98765}]})
		order.insert(ignore_permissions=True)
		mail = qe.get_sales_order_email(order.name)
		self.assertEqual(mail["recipients"], "qa@test-qa.example")
		self.assertIn("TEST-LPO", mail["message"])
		self._check_format(order, mail["message"])
		self._check_format(order, get_email_template(qe.ORDER_TEMPLATE, order.as_json())["message"])

	def test_first_wording_is_replaced(self):
		frappe.db.set_value("Email Template", qe.TEMPLATE, "response", qe._OLD_MESSAGE)
		qe.execute()
		self.assertIn("Amount in words", frappe.db.get_value("Email Template", qe.TEMPLATE, "response"))
		frappe.db.set_value("Email Template", qe.TEMPLATE, "response", "<p>Own wording</p>")
		qe.execute()
		self.assertEqual(frappe.db.get_value("Email Template", qe.TEMPLATE, "response"), "<p>Own wording</p>")
