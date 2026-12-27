"""Person names take letters only (setup/person_names.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.person_names import InvalidPersonNameError, is_person_name, validate_person_names

HOOK = "alantech_erp.setup.person_names.validate_person_names"


class TestPersonNames(IntegrationTestCase):
	def setUp(self):
		frappe.flags.alt_check_person_names = True
		self.addCleanup(frappe.flags.pop, "alt_check_person_names", None)

	def test_allowed_characters(self):
		for name in ("John", "Mohammed Rizwan", "V S"):
			self.assertTrue(is_person_name(name), name)
		for name in ("John2", "123", "J@ne", "A_B", "K. Nair", "O'Brien", "Anne-Marie", "José", "John\nX"):
			self.assertFalse(is_person_name(name), name)

	def test_each_name_field(self):
		for doctype in ("Employee", "Lead", "User", "Customer"):
			self.assertIn(HOOK, frappe.get_hooks("doc_events")[doctype]["validate"])
			for field in ("first_name", "middle_name", "last_name"):
				if not frappe.get_meta(doctype).has_field(field):
					continue
				validate_person_names(frappe.new_doc(doctype, **{field: "John"}))
				with self.assertRaises(InvalidPersonNameError, msg=f"{doctype}.{field}"):
					validate_person_names(frappe.new_doc(doctype, **{field: "John2"}))

	def test_customer_name(self):
		def check(name, customer_type):
			validate_person_names(frappe.new_doc("Customer", customer_name=name, customer_type=customer_type))

		check("Anakha", "Individual")
		for name in ("3M India", "Smith & Co. (India)", "A-One / Traders"):
			check(name, "Company")
			check(name, "Partnership")
			with self.assertRaises(InvalidPersonNameError, msg=name):
				check(name, "Individual")

	def test_unchanged_name_is_not_checked(self):
		user = frappe.get_doc("User", "Administrator")
		user.first_name = "Admin2"
		user._doc_before_save = frappe.copy_doc(user)
		validate_person_names(user)
		user.first_name = "Admin3"
		self.assertRaises(InvalidPersonNameError, validate_person_names, user)
