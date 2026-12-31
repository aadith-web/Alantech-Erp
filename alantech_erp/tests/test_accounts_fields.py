import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import accounts_fields
from alantech_erp.utils.msme_notification import check_msme_invoices, get_pending_msme_alerts

FIELD = {"dt": "Accounts Settings", "fieldname": "alt_msme_notification_days"}


class TestAccountsFields(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_cache(doctype="Accounts Settings")
		frappe.clear_cache(doctype="Journal Entry")

	def test_site_without_the_field(self):
		frappe.db.delete("Custom Field", FIELD)
		frappe.db.delete("Property Setter", {"doc_type": "Journal Entry", "field_name": "voucher_type", "property": "options"})
		frappe.clear_cache(doctype="Accounts Settings")
		frappe.clear_cache(doctype="Journal Entry")
		self.assertEqual(get_pending_msme_alerts(), [])
		check_msme_invoices()
		accounts_fields.execute()
		self.assertTrue(frappe.get_meta("Accounts Settings").has_field(FIELD["fieldname"]))
		self.assertIn("Petty Cash Issue", frappe.get_meta("Journal Entry").get_field("voucher_type").options)

	def test_reminder_off_stays_off(self):
		frappe.db.set_single_value("Accounts Settings", FIELD["fieldname"], 0)
		accounts_fields.execute()
		self.assertEqual(frappe.db.get_single_value("Accounts Settings", FIELD["fieldname"]), 0)
