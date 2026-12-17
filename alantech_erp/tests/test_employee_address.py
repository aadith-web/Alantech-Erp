"""Employee Current / Permanent Address fields (setup/employee_address.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup.employee_address import employee_letter_address, full_address


class TestEmployeeAddress(IntegrationTestCase):
	def test_fields(self):
		meta = frappe.get_meta("Employee")
		order = [df.fieldname for df in meta.fields]
		for kind in ("current", "permanent"):
			names = [f"{kind}_address"] + [f"alt_{kind}_{p}" for p in ("country", "state", "city", "zip_code")]
			start = order.index(names[0])
			self.assertEqual(order[start : start + 5], names)
			for name in names:
				self.assertFalse(meta.get_field(name).reqd, name)

	def test_full_address(self):
		employee = frappe._dict(
			current_address="12 MG Road", alt_current_city="Kochi", alt_current_state="Kerala",
			alt_current_zip_code="682001", alt_current_country="India",
		)
		self.assertEqual(full_address(employee, "current"), "12 MG Road\nKochi, Kerala 682001\nIndia")
		self.assertEqual(full_address(employee, "permanent"), "")
		self.assertEqual(full_address(frappe._dict(alt_current_zip_code="682001"), "current"), "682001")

	def test_letter_address(self):
		# only the Address text filled, as on older employees: printed as it is
		old = frappe._dict(permanent_address="House 1\nKochi 682001")
		self.assertEqual(employee_letter_address(old), "House 1\nKochi 682001")
		old.alt_current_country = "India"  # no current Address text: still the permanent one
		self.assertEqual(employee_letter_address(old), "House 1\nKochi 682001")
		old.current_address = "Flat 2"
		self.assertEqual(employee_letter_address(old), "Flat 2\nIndia")
		self.assertEqual(employee_letter_address(frappe._dict()), "")
		self.assertEqual(employee_letter_address(frappe._dict(alt_current_country="India")), "")
		self.assertEqual(
			employee_letter_address(frappe._dict(alt_current_country="India", alt_permanent_city="Kochi")), "Kochi"
		)
