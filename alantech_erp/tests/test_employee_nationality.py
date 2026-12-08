# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Nationality (Citizen) mandatory; Aadhaar + PAN mandatory for Indian nationals.

ClickUp: https://app.clickup.com/t/14yr2e57r7h, https://app.clickup.com/t/14yr2e57r7k

Covered:
- Nationality field: Link to Country, ticked in the import template.
- New employee refused without Nationality ("Citizen is required. Please select Nationality."),
  saved with it.
- Saved Nationality cannot be cleared on edit; an employee saved before the rule (no Nationality)
  can still be saved by the system with other changes.
- Data Import (Insert New Records) without Nationality fails the row with the same message.
- Nationality India: Aadhaar and PAN mandatory (new employee, changing to India, clearing one);
  other nationalities optional; unchanged older records still saved by the system.
- Aadhaar / PAN formats checked and normalised (spaces removed, PAN upper-cased).
- Aadhaar unique across employees (new and changed values); stored "2345 6789 0124".
- Nationality United Arab Emirates (ClickUp 14yr2e5945a): Emirates ID Number mandatory (new
  employee, changing to UAE, clearing it), not on first creation, other nationalities optional;
  format (784, year, 7 digits, Luhn check digit) with or without hyphens, stored
  784-1990-1234567-6; unique across employees; Data Import row error on the field.

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_nationality

Data: TEST-P13 employees inside a savepoint rolled back after each test.
"""

from unittest.mock import patch

import frappe

from alantech_erp.setup.employee_nationality import (
	AADHAAR_FIELD,
	EMIRATES_ID_FIELD,
	FIELD,
	InvalidIdentityNumberError,
	format_emirates_id,
	validate_indian_ids,
	validate_nationality,
	validate_uae_ids,
)

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

COMPANY = "Alantech Industries India Pvt Ltd"
PREFIX = "TEST-P13"
MESSAGE = "Citizen is required. Please select Nationality."
INDIA_MESSAGE = "Aadhaar Number and PAN Number are required when Nationality is India."
AADHAAR = "234567890124"  # valid Verhoeff check digit
AADHAAR_SHOWN = "2345 6789 0124"  # how the Employee stores it
PAN = "ABCPE1234F"  # 4th letter P: a person
UAE = "United Arab Emirates"
UAE_MESSAGE = "Emirates ID Number is required when Nationality is United Arab Emirates."
EMIRATES_ID = "784199012345676"  # valid Luhn check digit
EMIRATES_ID_SHOWN = "784-1990-1234567-6"  # how the Employee stores it
EMIRATES_ID_2 = "784198512345673"


def new_employee(first_name, **values):
	# new_doc, like the form and Data Import (a get_doc dict is only "new" once insert() starts)
	doc = frappe.new_doc("Employee")
	doc.update(
		{
			"first_name": f"{PREFIX} {first_name}",
			"gender": "Male",
			"date_of_birth": "1990-01-15",
			"date_of_joining": "2026-01-05",
			"company": COMPANY,
			"status": "Active",
			"create_user_automatically": 0,
			**values,
		}
	)
	return doc


class TestEmployeeNationality(TestCase):
	def setUp(self):
		frappe.db.savepoint("p13")
		self.addCleanup(frappe.db.rollback, save_point="p13")
		self.addCleanup(setattr, frappe.flags, "alt_check_employee_required", None)

	def check_on(self):
		frappe.flags.alt_check_employee_required = True

	def test_field(self):
		df = frappe.get_meta("Employee").get_field(FIELD)
		self.assertEqual((df.fieldtype, df.options, df.label), ("Link", "Country", "Nationality"))
		self.assertTrue(df.in_import_template)

	def test_new_employee_needs_nationality(self):
		self.check_on()
		doc = new_employee("New")
		with self.assertRaises(frappe.MandatoryError) as raised:
			validate_nationality(doc)
		self.assertIn(MESSAGE, str(raised.exception))
		doc.set(FIELD, "India")
		validate_nationality(doc)

	def test_cannot_be_cleared_on_edit(self):
		doc = new_employee("Edit", **{FIELD: "India"}).insert(ignore_permissions=True)
		self.check_on()
		doc.reload()
		doc.set(FIELD, None)
		with self.assertRaises(frappe.MandatoryError) as raised:
			doc.save(ignore_permissions=True)
		self.assertIn(MESSAGE, str(raised.exception))
		doc.reload()
		doc.update({FIELD: UAE, EMIRATES_ID_FIELD: EMIRATES_ID})
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Employee", doc.name, FIELD), UAE)

	def test_older_employee_without_nationality_still_saved(self):
		doc = new_employee("Older").insert(ignore_permissions=True)  # saved before the rule
		self.check_on()
		doc.reload()
		doc.middle_name = "Changed"
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Employee", doc.name, "middle_name"), "Changed")

	def test_skipped_in_other_tests(self):
		new_employee("Bare").insert(ignore_permissions=True)

	def test_data_import_row_without_nationality_blocked(self):
		self.check_on()
		csv = (
			"First Name,Company,Gender,Date of Birth,Date of Joining,Status,Nationality\n"
			f"{PREFIX} Import No,{COMPANY},Male,1990-01-15,2026-01-05,Active,\n"
		)
		file_doc = frappe.get_doc(
			{"doctype": "File", "file_name": "p13_nationality.csv", "content": csv, "is_private": 1}
		).insert(ignore_permissions=True)
		data_import = frappe.get_doc(
			{
				"doctype": "Data Import",
				"reference_doctype": "Employee",
				"import_type": "Insert New Records",
				"import_file": file_doc.file_url,
			}
		).insert(ignore_permissions=True)
		# only Nationality is checked here; the other create rules have their own tests. Data Import
		# commits each row and rolls back a failed one; both stay inside this test's savepoint.
		with (
			patch.object(frappe.db, "commit"),
			patch.object(frappe.db, "rollback"),
			patch("alantech_erp.setup.employee_validation.validate_required_on_create"),
		):
			data_import.get_importer().import_data()
		# the file is checked before importing (setup/employee_import_check.py, ClickUp 14yr2e587b3):
		# nothing is imported and the error is listed against the row
		self.assertFalse(frappe.get_all("Data Import Log", filters={"data_import": data_import.name}))
		data_import.reload()
		warnings = frappe.parse_json(data_import.template_warnings)
		self.assertIn(
			(2, "alt_nationality", MESSAGE),
			[(w["row"], (w.get("field") or {}).get("fieldname"), w["message"]) for w in warnings],
		)


class TestIndianIds(TestCase):
	def setUp(self):
		frappe.db.savepoint("p13_ids")
		self.addCleanup(frappe.db.rollback, save_point="p13_ids")
		frappe.flags.alt_check_employee_required = True
		self.addCleanup(setattr, frappe.flags, "alt_check_employee_required", None)

	def test_field_and_template(self):
		meta = frappe.get_meta("Employee")
		aadhaar = meta.get_field(AADHAAR_FIELD)
		self.assertEqual((aadhaar.fieldtype, aadhaar.label), ("Data", "Aadhaar Number"))
		self.assertEqual(aadhaar.insert_after, FIELD)
		for field in (AADHAAR_FIELD, "pan_number"):
			df = meta.get_field(field)
			self.assertEqual(df.mandatory_depends_on, "eval:doc.alt_nationality == 'India'")
			self.assertTrue(df.in_import_template)

	def test_new_indian_needs_both(self):
		doc = new_employee("Indian", **{FIELD: "India"})
		with self.assertRaises(frappe.MandatoryError) as raised:
			validate_indian_ids(doc)
		self.assertIn(INDIA_MESSAGE, str(raised.exception))
		self.assertIn("Aadhaar Number", str(raised.exception))
		self.assertIn("PAN Number", str(raised.exception))
		doc.set(AADHAAR_FIELD, AADHAAR)
		with self.assertRaises(frappe.MandatoryError) as raised:
			validate_indian_ids(doc)
		self.assertIn("Missing: <strong>PAN Number</strong>", str(raised.exception))
		doc.pan_number = PAN
		validate_indian_ids(doc)

	def test_other_nationality_optional(self):
		validate_indian_ids(new_employee("Emirati", **{FIELD: "United Arab Emirates"}))

	def test_changing_to_india_or_clearing_refused(self):
		frappe.flags.alt_check_employee_required = None
		doc = new_employee("Change", **{FIELD: "United Arab Emirates"}).insert(ignore_permissions=True)
		frappe.flags.alt_check_employee_required = True
		doc.reload()
		doc.set(FIELD, "India")
		with self.assertRaises(frappe.MandatoryError):
			doc.save(ignore_permissions=True)
		doc.reload()
		doc.update({FIELD: "India", AADHAAR_FIELD: AADHAAR, "pan_number": PAN})
		doc.save(ignore_permissions=True)
		doc.reload()
		doc.pan_number = None
		with self.assertRaises(frappe.MandatoryError):
			doc.save(ignore_permissions=True)

	def test_unchanged_older_indian_still_saved(self):
		frappe.flags.alt_check_employee_required = None
		doc = new_employee("Older Indian", **{FIELD: "India"}).insert(ignore_permissions=True)
		frappe.flags.alt_check_employee_required = True
		doc.reload()
		doc.middle_name = "Changed"
		doc.save(ignore_permissions=True)  # Aadhaar / PAN untouched: a system save goes through

	def test_formats_normalised_and_checked(self):
		doc = new_employee("Format", **{FIELD: "India", AADHAAR_FIELD: " 2345 6789-0124 ", "pan_number": " abcpe1234f"})
		validate_indian_ids(doc)
		self.assertEqual(doc.get(AADHAAR_FIELD), AADHAAR_SHOWN)
		self.assertEqual(doc.pan_number, PAN)
		for aadhaar in ("123456789012", "23456789012", "23456789012A", "234567890123"):  # last: check digit
			doc = new_employee("Bad", **{FIELD: "India", AADHAAR_FIELD: aadhaar, "pan_number": PAN})
			with self.assertRaises(InvalidIdentityNumberError, msg=aadhaar):
				validate_indian_ids(doc)
		for pan in ("ABCD1234F", "ABCDE12345", "12345ABCDE", "ABCDE1234F"):  # last: D no holder type
			doc = new_employee("Bad", **{FIELD: "India", AADHAAR_FIELD: AADHAAR, "pan_number": pan})
			with self.assertRaises(InvalidIdentityNumberError, msg=pan):
				validate_indian_ids(doc)

	def test_old_malformed_pan_not_rechecked(self):
		frappe.flags.alt_check_employee_required = None
		doc = new_employee("Old PAN").insert(ignore_permissions=True)
		frappe.db.set_value("Employee", doc.name, "pan_number", "OLD123")
		frappe.flags.alt_check_employee_required = True
		doc.reload()
		doc.middle_name = "Changed"
		doc.save(ignore_permissions=True)

	def test_duplicate_aadhaar_refused(self):
		# checked whether or not the create rules are on (they would also want Branch etc. here)
		frappe.flags.alt_check_employee_required = None
		first = new_employee("Aadhaar One", **{FIELD: "India", AADHAAR_FIELD: AADHAAR, "pan_number": PAN})
		first.insert(ignore_permissions=True)
		# also when typed with spaces, and on another nationality
		second = new_employee("Aadhaar Two", **{FIELD: "United Arab Emirates", AADHAAR_FIELD: "2345 6789 0124"})
		with self.assertRaises(frappe.DuplicateEntryError) as raised:
			second.insert(ignore_permissions=True)
		self.assertIn(f"Aadhaar Number <strong>{AADHAAR_SHOWN}</strong> already belongs to", str(raised.exception))
		self.assertIn(first.name, str(raised.exception))
		# changing an existing employee to that number is refused too; its own number is fine
		other = new_employee("Aadhaar Three").insert(ignore_permissions=True)
		other.reload()
		other.set(AADHAAR_FIELD, AADHAAR)
		with self.assertRaises(frappe.DuplicateEntryError):
			other.save(ignore_permissions=True)
		first.reload()
		first.middle_name = "Changed"
		first.save(ignore_permissions=True)

	def test_aadhaar_grouped_and_old_digits_only_value_still_unique(self):
		from alantech_erp.setup.employee_nationality import format_aadhaar

		self.assertEqual(format_aadhaar("234567890124"), AADHAAR_SHOWN)
		self.assertEqual(format_aadhaar(" 2345-6789.0124 "), AADHAAR_SHOWN)
		self.assertEqual(format_aadhaar("2345678901"), "2345678901")  # not 12 digits: left for the check
		frappe.flags.alt_check_employee_required = None
		old = new_employee("Aadhaar Old").insert(ignore_permissions=True)
		frappe.db.set_value("Employee", old.name, AADHAAR_FIELD, AADHAAR)  # stored before the grouping
		with self.assertRaises(frappe.DuplicateEntryError):
			new_employee("Aadhaar New", **{AADHAAR_FIELD: AADHAAR_SHOWN}).insert(ignore_permissions=True)


class TestUaeIds(TestCase):
	"""Emirates ID Number for Nationality United Arab Emirates (ClickUp 14yr2e5945a)."""

	def setUp(self):
		frappe.db.savepoint("p13_uae")
		self.addCleanup(frappe.db.rollback, save_point="p13_uae")
		frappe.flags.alt_check_employee_required = True
		self.addCleanup(setattr, frappe.flags, "alt_check_employee_required", None)
		# only the Emirates ID rule is under test: the create rules (Department, Branch, Mobile...)
		# would refuse these bare test employees first
		required = patch("alantech_erp.setup.employee_validation.validate_required_on_create")
		required.start()
		self.addCleanup(required.stop)

	def insert_without_rules(self, first_name, **values):
		frappe.flags.alt_check_employee_required = None
		name = new_employee(first_name, **values).insert(ignore_permissions=True).name
		frappe.flags.alt_check_employee_required = True
		# loaded fresh, as the form does: the inserted object keeps creation's ignore_mandatory flag
		return frappe.get_doc("Employee", name)

	def test_field_and_template(self):
		df = frappe.get_meta("Employee").get_field(EMIRATES_ID_FIELD)
		self.assertEqual((df.fieldtype, df.label), ("Data", "Emirates ID Number"))
		self.assertEqual(df.insert_after, AADHAAR_FIELD)
		self.assertEqual(df.mandatory_depends_on, "eval:doc.alt_nationality == 'United Arab Emirates' && !doc.__islocal")
		self.assertTrue(df.in_import_template)

	def test_shown_for_their_nationality_only(self):
		# Aadhaar for India, Emirates ID for the UAE, on the form
		meta = frappe.get_meta("Employee")
		self.assertEqual(meta.get_field(AADHAAR_FIELD).depends_on, "eval:doc.alt_nationality == 'India'")
		self.assertEqual(meta.get_field(EMIRATES_ID_FIELD).depends_on, f"eval:doc.alt_nationality == '{UAE}'")

	def test_new_emirati_needs_emirates_id(self):
		doc = new_employee("Emirati New", **{FIELD: UAE})
		with self.assertRaises(frappe.MandatoryError) as raised:
			validate_uae_ids(doc)
		self.assertIn(UAE_MESSAGE, str(raised.exception))
		doc.set(EMIRATES_ID_FIELD, EMIRATES_ID)
		validate_uae_ids(doc)

	def test_first_creation_not_blocked(self):
		# like Aadhaar / PAN: Employee creation skips the mandatory rules (ignore_mandatory)
		doc = new_employee("Emirati First", **{FIELD: UAE})
		doc.flags.ignore_mandatory = True
		validate_uae_ids(doc)

	def test_other_nationality_optional(self):
		validate_uae_ids(new_employee("Indian", **{FIELD: "India"}))
		validate_uae_ids(new_employee("Blank"))

	def test_indian_does_not_need_emirates_id_nor_emirati_aadhaar(self):
		validate_indian_ids(new_employee("Emirati Aadhaar", **{FIELD: UAE, EMIRATES_ID_FIELD: EMIRATES_ID}))

	def test_changing_to_uae_or_clearing_refused(self):
		doc = self.insert_without_rules("Change UAE", **{FIELD: "Germany"})
		doc.set(FIELD, UAE)
		with self.assertRaises(frappe.MandatoryError) as raised:
			doc.save(ignore_permissions=True)
		self.assertIn(UAE_MESSAGE, str(raised.exception))
		doc.reload()
		doc.update({FIELD: UAE, EMIRATES_ID_FIELD: EMIRATES_ID})
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Employee", doc.name, EMIRATES_ID_FIELD), EMIRATES_ID_SHOWN)
		doc.reload()
		doc.set(EMIRATES_ID_FIELD, None)
		with self.assertRaises(frappe.MandatoryError):
			doc.save(ignore_permissions=True)

	def test_unchanged_older_emirati_still_saved(self):
		doc = self.insert_without_rules("Older Emirati", **{FIELD: UAE})
		doc.middle_name = "Changed"
		doc.save(ignore_permissions=True)  # Nationality / Emirates ID untouched: a system save goes through

	def test_format_with_or_without_hyphens(self):
		for typed in (EMIRATES_ID, EMIRATES_ID_SHOWN, " 784 1990 1234567 6 ", "784.1990.1234567.6"):
			doc = new_employee("Format", **{FIELD: UAE, EMIRATES_ID_FIELD: typed})
			validate_uae_ids(doc)
			self.assertEqual(doc.get(EMIRATES_ID_FIELD), EMIRATES_ID_SHOWN, typed)
		self.assertEqual(format_emirates_id("78419901234"), "78419901234")  # not 15 digits: left for the check

	def test_invalid_numbers_refused(self):
		cases = {
			"784-1990-1234567-0": "check digit does not match",  # Luhn
			"785-1990-1234567-6": "It should look like",  # not 784
			"784-1890-1234567-6": "It should look like",  # year block not 19xx / 20xx
			"7841990123456": "It should look like",  # 13 digits
			"784-1990-123456A-6": "It should look like",  # a letter
		}
		for typed, message in cases.items():
			doc = new_employee("Bad", **{FIELD: UAE, EMIRATES_ID_FIELD: typed})
			with self.assertRaises(InvalidIdentityNumberError, msg=typed) as raised:
				validate_uae_ids(doc)
			self.assertIn(message, str(raised.exception), typed)
			self.assertIn("Emirates ID", str(raised.exception), typed)

	def test_format_checked_for_any_nationality(self):
		with self.assertRaises(InvalidIdentityNumberError):
			validate_uae_ids(new_employee("Indian Bad", **{FIELD: "India", EMIRATES_ID_FIELD: "784-1990-1234567-0"}))

	def test_duplicate_emirates_id_refused(self):
		frappe.flags.alt_check_employee_required = None
		first = new_employee("Emirates One", **{FIELD: UAE, EMIRATES_ID_FIELD: EMIRATES_ID}).insert(
			ignore_permissions=True
		)
		# typed with hyphens, on another nationality: still the same number
		second = new_employee("Emirates Two", **{FIELD: "India", EMIRATES_ID_FIELD: EMIRATES_ID_SHOWN})
		with self.assertRaises(frappe.DuplicateEntryError) as raised:
			second.insert(ignore_permissions=True)
		self.assertIn(
			f"Emirates ID Number <strong>{EMIRATES_ID_SHOWN}</strong> already belongs to", str(raised.exception)
		)
		self.assertIn(first.name, str(raised.exception))
		# an older record saved digits only is still found
		frappe.db.set_value("Employee", first.name, EMIRATES_ID_FIELD, EMIRATES_ID)
		with self.assertRaises(frappe.DuplicateEntryError):
			new_employee("Emirates Three", **{EMIRATES_ID_FIELD: EMIRATES_ID_SHOWN}).insert(ignore_permissions=True)
		# its own number is fine, another number is fine
		first.reload()
		first.middle_name = "Changed"
		first.save(ignore_permissions=True)
		new_employee("Emirates Four", **{EMIRATES_ID_FIELD: EMIRATES_ID_2}).insert(ignore_permissions=True)

	def test_data_import_row_without_emirates_id(self):
		from alantech_erp.setup.employee_import_check import HOOK_FIELDS

		self.assertEqual(
			HOOK_FIELDS["alantech_erp.setup.employee_nationality.validate_uae_ids"], (EMIRATES_ID_FIELD,)
		)
