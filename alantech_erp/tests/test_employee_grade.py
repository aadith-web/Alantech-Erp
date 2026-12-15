# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Employee Grade Level / Band / Sub Bands (setup/employee_grade.py, ClickUp 14yr2e586v1).

Covered:
- after_migrate: custom fields on Employee Grade, Sub Band master A to E.
- L3-B3 style grade with five sub band rows A to E and gross amounts; Default Salary Structure kept.
- Level / Band Links to the Employee Level / Employee Band masters (L1-B1 to L10-B10 seeded,
  HR may add more), Band always the Level's own (test grades take a Level over from
  the site's grade inside the savepoint); Level + Band unique across grades; a sub band once per grade; Gross Amount above zero.
- get_gross_amount for the Create Salary Structure popup.
- Sub Band master (ClickUp 14yr2e586v2): Link not text, unique trimmed names, in-use bands cannot
  be deleted, HR Manager edits / HR User reads, HR Setup sidebar entry after Employee Grade.
- Employee Category master: Link not text, PDF categories seeded, categories already typed on
  grades added, trimmed unique names, HR Manager edits / HR User reads, sidebar after Sub Band.
- ClickUp 14yr2e597h6: Level and Band mandatory (new and saved grades); a Level another grade has is
  reported by get_level_defaults (used_by) for the form; Employee Category, Minimum and Maximum Gross
  are list columns and filters; the list script (row delete) is hooked. The form behaviour (inline
  duplicates, one Add Row, row delete with confirmation) is tested with Playwright
  (apps/alantech_erp/ui_tests/tests/employee_grade.spec.js).
- ClickUp 14yr2e59611: Employee Category, Minimum Gross and Default Salary Structure mandatory (new
  and saved grades, Maximum Gross optional); the category dropdown lists every enabled category, the used ones described
  "Used by grade ..." after the free ones, all of them (no 10-row page); category_owner_of for the
  form's inline check. Close, Connections and Delete on the form: Playwright
  (apps/alantech_erp/ui_tests/tests/employee_grade_form.spec.js).

Run:
    bench --site alantech.localhost run-tests --module alantech_erp.tests.test_employee_grade

Data: _Test-EG-* grades inside a savepoint rolled back after each test.
"""

import frappe

from alantech_erp.setup import employee_grade as eg

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

GROSS = {"A": 30000, "B": 32000, "C": 34000, "D": 36000, "E": 38500}


def free_level(level):
	"""The site's own grade on `level` gives it up (call inside a savepoint)."""
	frappe.db.sql(
		f"update `tabEmployee Grade` set `{eg.LEVEL}` = null, `{eg.BAND}` = null "
		f"where `name` not like %s and `{eg.LEVEL}` = %s",
		("\\_Test-%", level.strip()),
	)


def free_category(category):
	"""The site's own grade with `category` gives it up (call inside a savepoint)."""
	frappe.db.sql(
		f"update `tabEmployee Grade` set `{eg.CATEGORY}` = null where `{eg.CATEGORY}` = %s", category
	)


_test_levels = iter(range(900, 1000))


def test_level():
	"""A new L9xx level (and band) no grade uses, for a grade whose Level does not matter (a Level
	is mandatory, ClickUp 14yr2e597h6). Created inside the test's savepoint."""
	while True:
		name = f"L{next(_test_levels)}"
		if not frappe.db.exists("Employee Level", name) and not frappe.db.exists("Employee Band", f"B{name[1:]}"):
			return eg.create_level(name)["name"]


_test_categories = iter(range(1, 1000))


def test_category():
	"""A new Employee Category no grade has (Employee Category is mandatory and on one grade only,
	ClickUp 14yr2e59611). Created inside the test's savepoint."""
	while True:
		name = f"_Test Grade Category {next(_test_categories)}"
		if not frappe.db.exists("Employee Category", name):
			return frappe.get_doc({"doctype": "Employee Category", "employee_category": name}).insert().name


def any_structure():
	"""A submitted Salary Structure, the Default Salary Structure when there is one."""
	return frappe.db.get_value("Salary Structure", {"name": "Default Salary Structure", "docstatus": 1}, "name") or (
		frappe.db.get_value("Salary Structure", {"docstatus": 1}, "name")
	)


def required_values(rows=None):
	"""Employee Category, Minimum Gross and Default Salary Structure for a test grade (mandatory,
	ClickUp 14yr2e59611)."""
	return {eg.CATEGORY: test_category(), eg.MIN_GROSS: min((rows or {"A": 1000}).values()) or 1,
	        eg.STRUCTURE: any_structure()}


def make_grade(name, level=None, band=None, rows=None, free=True, **extra):
	"""A test grade. Band follows the Level; no Level given: a new test level (test_level); no
	Employee Category / Minimum Gross given: a new test category and the lowest sub band gross.
	`free`: the site's own grade on that Level gives it up first (inside the test's savepoint,
	rolled back after the test)."""
	level = level or test_level()
	if level and free:
		free_level(level)
	extra = {**required_values(rows), **extra}
	return frappe.get_doc(
		{
			"doctype": "Employee Grade",
			"__newname": name,
			eg.LEVEL: level,
			eg.BAND: band,
			# Sub Bands are required: one row unless the test gives its own
			eg.SUB_BANDS: [{"sub_band": s, "gross_amount": g} for s, g in (rows or {"A": 1000}).items()],
			**extra,
		}
	).insert()


class TestEmployeeGrade(TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		eg.execute()

	def setUp(self):
		frappe.db.savepoint("grade_test")
		self.addCleanup(frappe.db.rollback, save_point="grade_test")

	def test_setup_fields_and_sub_bands(self):
		meta = frappe.get_meta("Employee Grade")
		for field in (eg.LEVEL, eg.BAND, eg.SUB_BANDS, "default_salary_structure", "default_base_pay"):
			with self.subTest(field=field):
				self.assertTrue(meta.has_field(field))
		self.assertEqual(meta.get_field(eg.SUB_BANDS).options, "Employee Grade Sub Band")
		for sub_band in eg.DEFAULT_SUB_BANDS:
			self.assertTrue(frappe.db.exists("Sub Band", sub_band))

	def test_level_and_band_are_links_to_masters(self):
		meta = frappe.get_meta("Employee Grade")
		self.assertEqual((meta.get_field(eg.LEVEL).fieldtype, meta.get_field(eg.LEVEL).options), ("Link", "Employee Level"))
		band = meta.get_field(eg.BAND)
		self.assertEqual((band.fieldtype, band.options, band.fetch_from, band.read_only), ("Link", "Employee Band", f"{eg.LEVEL}.band", 1))
		with self.assertRaises(frappe.LinkValidationError):
			make_grade("_Test-EG-1", "_Test-No-Such-Level")

	def test_levels_and_bands_seeded(self):
		for name, row in eg.PDF_LEVELS.items():
			with self.subTest(level=name):
				self.assertEqual(frappe.db.get_value("Employee Level", name, "band"), row[0])
		# dropdown order: the number in the name, so L10 comes after L9
		order = frappe.get_all("Employee Level", filters={"name": ["in", list(eg.PDF_LEVELS)]}, order_by="sort_order asc", pluck="name")
		self.assertEqual(order, list(eg.PDF_LEVELS))

	def test_new_level_and_band(self):
		"""HR adds a level with its own band; a grade on it gets that band."""
		frappe.get_doc({"doctype": "Employee Band", "band": " _Test-B11 "}).insert()
		level = frappe.get_doc({"doctype": "Employee Level", "level": "_Test-L11", "band": "_Test-B11"}).insert()
		self.assertEqual((level.name, level.band), ("_Test-L11", "_Test-B11"))
		grade = make_grade("_Test-EG-1", "_Test-L11", "B1")
		self.assertEqual(grade.get(eg.BAND), "_Test-B11")
		self.assertEqual(eg.get_level_defaults("_Test-L11", grade.name), {eg.BAND: "_Test-B11"})  # no PDF figures
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("Employee Level", "_Test-L11")

	def test_band_follows_level(self):
		grade = make_grade("_Test-EG-1", "L3", "B4")  # another band is replaced
		self.assertEqual(grade.get(eg.BAND), "B3")
		free_level("L10")
		grade.set(eg.LEVEL, "L10")
		grade.save()
		self.assertEqual(grade.get(eg.BAND), "B10")
		grade.set(eg.LEVEL, None)  # Level and Band are mandatory (ClickUp 14yr2e597h6)
		with self.assertRaises(eg.LevelBandRequiredError):
			grade.save()

	def test_typed_level_created_with_its_band(self):
		"""L<n> typed on the form: the level and band B<n> are created (create_level)."""
		for name in ("L97", "B97"):  # numbers no real level uses
			for doctype in ("Employee Level", "Employee Band"):
				frappe.db.delete(doctype, {"name": name})
		self.assertEqual(eg.create_level(" l97 "), {"name": "L97", "band": "B97", "enabled": 1, "created": 1})
		self.assertEqual(frappe.db.get_value("Employee Level", "L97", "band"), "B97")
		self.assertEqual(frappe.db.get_value("Employee Level", "L97", "sort_order"), 97)
		self.assertEqual(eg.create_level("L97"), {"name": "L97", "band": "B97", "enabled": 1})  # already there
		self.assertEqual(frappe.db.count("Employee Level", {"name": "L97"}), 1)
		self.assertEqual(make_grade("_Test-EG-1", "L97").get(eg.BAND), "B97")
		self.assertEqual(eg.create_level("L3")["band"], "B3")  # existing PDF level untouched
		self.assertEqual(frappe.db.get_value("Employee Level", "L3", "band"), "B3")
		with self.assertRaises(frappe.ValidationError):
			eg.create_level("Senior")  # not L<n>: the Employee Level form, with its band
		hr_user = make_user("_test-sb-hru@example.com", ["HR User"])
		frappe.set_user(hr_user)
		try:
			with self.assertRaises(frappe.PermissionError):
				eg.create_level("L98")
		finally:
			frappe.set_user("Administrator")

	def test_level_form_sets_numbered_band(self):
		"""Employee Level L<n> saved without a band: B<n> is set, and created when new."""
		frappe.db.delete("Employee Level", {"name": "L96"})
		frappe.db.delete("Employee Band", {"name": "B96"})
		level = frappe.get_doc({"doctype": "Employee Level", "level": "L96"}).insert()
		self.assertEqual(level.band, "B96")
		self.assertTrue(frappe.db.exists("Employee Band", "B96"))
		level.band = "B2"  # another band is put back to the number's
		level.save()
		self.assertEqual(level.band, "B96")
		with self.assertRaises(frappe.ValidationError):  # not L<n>: a band must be picked
			frappe.get_doc({"doctype": "Employee Level", "level": "_Test-Senior"}).insert()

	def test_dropdown_in_level_order(self):
		rows = eg.level_band_query("Employee Level", "", "name", 0, 50, {"enabled": 1})
		names = [row[0] for row in rows if row[0] in eg.PDF_LEVELS]
		self.assertEqual(names, list(eg.PDF_LEVELS))  # L1, L2 ... L10, not L1, L10, L2
		self.assertIn(("L3", "B3"), [tuple(row) for row in rows])
		# beyond Frappe's 10 a page: a level added after L10 is listed too
		frappe.get_doc({"doctype": "Employee Level", "level": "_Test-L-Last", "band": "B1", "sort_order": 999}).insert()
		rows = eg.level_band_query("Employee Level", "", "name", 0, 10, {"enabled": 1})
		self.assertEqual(rows[-1][0], "_Test-L-Last")
		bands = [row[0] for row in eg.level_band_query("Employee Band", "", "name", 0, 50, {})]
		self.assertLess(bands.index("B2"), bands.index("B10"))
		self.assertEqual([row[0] for row in eg.level_band_query("Employee Level", "L1", "name", 0, 50, {"name": "L1"})], ["L1"])
		self.assertIn("standard_queries", dir(__import__("alantech_erp.hooks", fromlist=["x"])))

	def test_new_grade_named_by_grade_code(self):
		frappe.db.delete("Employee Grade", {eg.LEVEL: "L95"})
		eg.create_level("L95")  # a level no real grade uses
		grade = frappe.get_doc(
			{"doctype": "Employee Grade", eg.LEVEL: "L95", eg.SUB_BANDS: [{"sub_band": "A", "gross_amount": 1000}],
			 **required_values()}
		).insert()
		self.assertEqual(grade.name, "L95-B95")
		# a name given explicitly is kept (Data Import ID, API)
		self.assertEqual(make_grade("_Test-EG-1").name, "_Test-EG-1")
		with self.assertRaises(frappe.ValidationError):  # no name and no Level
			frappe.get_doc({"doctype": "Employee Grade"}).insert()
		self.assertIn(
			"alantech_erp.setup.employee_grade.before_insert",
			frappe.get_hooks("doc_events")["Employee Grade"]["before_insert"],
		)

	def test_base_pay_always_shown(self):
		self.assertFalse(frappe.get_meta("Employee Grade").get_field("default_base_pay").depends_on)

	def test_level_defaults_from_pdf(self):
		free_level("L2")  # the site's L2 grade gives up its Level (else used_by is returned)
		free_level("L10")
		free_category("Operator / Skilled Technician")  # the site's L2 grade gives it up
		self.assertEqual(
			eg.get_level_defaults("L2"),
			{
				eg.BAND: "B2",
				eg.CATEGORY: "Operator / Skilled Technician",
				eg.MIN_GROSS: 18000,
				eg.MAX_GROSS: 22000,
				eg.SUB_BANDS: [
					{"sub_band": s, "gross_amount": g}
					for s, g in zip("ABCDE", (18000, 19000, 20000, 21000, 22000))
				],
			},
		)
		frappe.db.set_value("Sub Band", "E", "enabled", 0)
		self.assertEqual([r["sub_band"] for r in eg.get_level_defaults("L2")[eg.SUB_BANDS]], list("ABCD"))
		self.assertEqual(eg.get_level_defaults("L10")[eg.MAX_GROSS], 0)  # "1,20,000 onwards"
		self.assertIsNone(eg.get_level_defaults("_Test-No-Such-Level"))
		frappe.db.set_value("Employee Category", "Operator / Skilled Technician", "enabled", 0)
		self.assertIsNone(eg.get_level_defaults("L2")[eg.CATEGORY])  # disabled: left out

	def test_pdf_levels_match_grades_file(self):
		from alantech_erp.patches.v16.employee_grades_from_pdf import read_grades

		for grade in read_grades():
			with self.subTest(grade=grade.name):
				band, category, low, high = eg.PDF_LEVELS[grade[eg.LEVEL]]
				self.assertEqual(
					(grade[eg.BAND], grade[eg.CATEGORY], grade[eg.MIN_GROSS], grade.get(eg.MAX_GROSS) or 0),
					(band, category, low, high),
				)
				self.assertEqual(
					[(row.sub_band, row.gross_amount) for row in grade[eg.SUB_BANDS]],
					list(zip(eg.DEFAULT_SUB_BANDS, eg.PDF_SUB_BANDS[grade[eg.LEVEL]])),
				)

	def test_seed_does_not_recreate_deleted_sub_band(self):
		frappe.delete_doc("Sub Band", "E", force=True)
		eg.execute()
		self.assertFalse(frappe.db.exists("Sub Band", "E"))

	def test_grade_with_five_sub_bands(self):
		structure = frappe.db.get_value("Salary Structure", {"docstatus": 1}, "name")
		grade = make_grade(
			"_Test-EG-L3-B3", "L1", "B10", GROSS, default_salary_structure=structure, default_base_pay=38500
		)
		grade.reload()
		self.assertEqual((grade.get(eg.LEVEL), grade.get(eg.BAND)), ("L1", "B1"))
		self.assertEqual({r.sub_band: r.gross_amount for r in grade.get(eg.SUB_BANDS)}, GROSS)
		self.assertEqual(grade.default_salary_structure, structure)

	def test_level_and_band_unique(self):
		make_grade("_Test-EG-1", "L1")
		with self.assertRaises(eg.DuplicateGradeLevelError):
			make_grade("_Test-EG-2", "L1", free=False)
		make_grade("_Test-EG-3", "L2")  # other level: allowed

	def test_resave_own_grade_allowed(self):
		grade = make_grade("_Test-EG-1", "L1", None, GROSS)
		grade.save()

	def test_sub_band_once_per_grade(self):
		grade = make_grade("_Test-EG-1", "L2", None, {"A": 40000})
		grade.append(eg.SUB_BANDS, {"sub_band": "A", "gross_amount": 41000})
		with self.assertRaises(eg.DuplicateSubBandError):
			grade.save()
		make_grade("_Test-EG-2", "L3", None, {"A": 50000})  # same sub band, other grade: allowed

	def test_sub_bands_required(self):
		self.assertTrue(frappe.get_meta("Employee Grade").get_field(eg.SUB_BANDS).reqd)
		with self.assertRaises(eg.NoSubBandsError):  # new grade
			frappe.get_doc({"doctype": "Employee Grade", "__newname": "_Test-EG-1", eg.LEVEL: test_level(),
			                **required_values()}).insert()
		grade = make_grade("_Test-EG-2")
		grade.set(eg.SUB_BANDS, [])
		with self.assertRaises(eg.NoSubBandsError):  # saved grade
			grade.save()

	def test_gross_amount_above_zero(self):
		with self.assertRaises(eg.InvalidGrossAmountError):
			make_grade("_Test-EG-1", "L4", None, {"A": 0})

	def test_get_gross_amount(self):
		make_grade("_Test-EG-1", "L1", None, GROSS)
		self.assertEqual(eg.get_gross_amount("_Test-EG-1", "E"), 38500)
		self.assertIsNone(eg.get_gross_amount("_Test-EG-1", "Z"))

	def test_hooks(self):
		self.assertIn(
			"alantech_erp.setup.employee_grade.validate",
			frappe.get_hooks("doc_events")["Employee Grade"]["validate"],
		)
		self.assertIn("alantech_erp.setup.employee_grade.execute", frappe.get_hooks("after_migrate"))


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.set("roles", [{"role": role} for role in roles])
	user.save(ignore_permissions=True)
	return email


class TestSubBandMaster(TestCase):
	"""Sub Band master (ClickUp 14yr2e586v2): a Link from a master, not typed text."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		eg.execute()

	def setUp(self):
		frappe.db.savepoint("sub_band_test")
		self.addCleanup(frappe.db.rollback, save_point="sub_band_test")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_sub_band_is_a_link_to_the_master(self):
		field = frappe.get_meta("Employee Grade Sub Band").get_field("sub_band")
		self.assertEqual((field.fieldtype, field.options, field.reqd), ("Link", "Sub Band", 1))
		with self.assertRaises(frappe.LinkValidationError):
			make_grade("_Test-EG-1", "L5", None, {"_Test-No-Such-Band": 1000})

	def test_name_trimmed_and_unique(self):
		doc = frappe.get_doc({"doctype": "Sub Band", "sub_band": " _Test-F "}).insert()
		self.assertEqual(doc.name, "_Test-F")
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": "Sub Band", "sub_band": "_Test-F"}).insert()

	def test_used_sub_band_cannot_be_deleted(self):
		make_grade("_Test-EG-1", "L6", None, {"A": 1000})
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("Sub Band", "A")

	def test_permissions(self):
		hr_manager = make_user("_test-sb-hrm@example.com", ["HR Manager"])
		hr_user = make_user("_test-sb-hru@example.com", ["HR User"])
		for ptype in ("read", "create", "write", "delete"):
			self.assertTrue(frappe.has_permission("Sub Band", ptype, user=hr_manager), ptype)
		self.assertTrue(frappe.has_permission("Sub Band", "read", user=hr_user))
		for ptype in ("create", "write", "delete"):
			self.assertFalse(frappe.has_permission("Sub Band", ptype, user=hr_user), ptype)

	def sidebar_labels(self):
		from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar

		frappe.clear_cache()
		return [item["label"] for item in resolve_sidebar(eg.SIDEBAR_MODULE, "Administrator").items]

	def wipe_site_layer(self):
		for name in frappe.get_all("Custom Sidebar", filters={"module": eg.SIDEBAR_MODULE}, pluck="name"):
			frappe.delete_doc("Custom Sidebar", name, force=True, ignore_permissions=True)

	def test_sidebar_sub_band_after_employee_grade(self):
		self.wipe_site_layer()
		eg.add_sub_band_to_sidebar()
		eg.add_sub_band_to_sidebar()
		labels = self.sidebar_labels()
		self.assertEqual(labels.count("Sub Band"), 1)
		self.assertEqual(labels[labels.index("Employee Grade") + 1], "Sub Band")
		self.assertEqual(labels[-1], "Settings")

	def test_sidebar_hr_arrangement_kept(self):
		from frappe.desk.doctype.custom_sidebar.custom_sidebar import _save_customization

		self.wipe_site_layer()
		_save_customization(eg.SIDEBAR_MODULE, [{"type": "Link", "link_type": "DocType", "link_to": "HR Settings"}], None)
		eg.add_sub_band_to_sidebar()
		layer = frappe.get_doc("Custom Sidebar", {"module": eg.SIDEBAR_MODULE, "user": ""})
		rows = [(row.link_to, row.added) for row in layer.sidebar_items]
		# HR's row kept, Sub Band appended, Employee Category right after Sub Band
		self.assertEqual(
			rows,
			[("HR Settings", 0), ("Sub Band", 1), ("Employee Category", 1), ("Employee Level", 1), ("Employee Band", 1)],
		)
		self.assertIn("Sub Band", self.sidebar_labels())


class TestEmployeeCategoryMaster(TestCase):
	"""Employee Category on the grade: a Link to the Employee Category master, not typed text."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		eg.execute()

	def setUp(self):
		frappe.db.savepoint("category_test")
		self.addCleanup(frappe.db.rollback, save_point="category_test")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_category_is_a_link_to_the_master(self):
		field = frappe.get_meta("Employee Grade").get_field(eg.CATEGORY)
		self.assertEqual((field.fieldtype, field.options), ("Link", "Employee Category"))
		with self.assertRaises(frappe.LinkValidationError):
			make_grade("_Test-EG-1", "L7", None, **{eg.CATEGORY: "_Test No Such Category"})
		frappe.get_doc({"doctype": "Employee Category", "employee_category": "_Test Category"}).insert()
		grade = make_grade("_Test-EG-2", "L8", None, **{eg.CATEGORY: "_Test Category"})
		self.assertEqual(grade.get(eg.CATEGORY), "_Test Category")

	def test_category_on_one_grade_only(self):
		frappe.get_doc({"doctype": "Employee Category", "employee_category": "_Test Once"}).insert()
		first = make_grade("_Test-EG-1", **{eg.CATEGORY: "_Test Once"})
		first.save()  # its own category: fine
		with self.assertRaises(eg.DuplicateCategoryError):
			make_grade("_Test-EG-2", **{eg.CATEGORY: "_Test Once"})
		# the dropdown: marked used for another grade (ClickUp 14yr2e59611), free for its own
		listed = lambda grade: dict(eg.category_query("Employee Category", "_Test Once", "name", 0, 10, {"grade": grade}))
		self.assertEqual(listed("")["_Test Once"], "Used by grade _Test-EG-1")
		self.assertEqual(listed("_Test-EG-1")["_Test Once"], "")
		# PDF defaults leave out a category another grade has
		free_level("L1")  # else get_level_defaults reports the site's L1 grade (used_by)
		free_category("Trainee / Support Staff")
		make_grade("_Test-EG-3", **{eg.CATEGORY: "Trainee / Support Staff"})
		self.assertIsNone(eg.get_level_defaults("L1")[eg.CATEGORY])
		self.assertEqual(eg.get_level_defaults("L1", "_Test-EG-3")[eg.CATEGORY], "Trainee / Support Staff")

	def test_pdf_categories_seeded(self):
		frappe.db.delete("Employee Category")
		eg.add_categories()
		for category in eg.DEFAULT_CATEGORIES:
			with self.subTest(category=category):
				self.assertTrue(frappe.db.exists("Employee Category", category))

	def test_category_typed_on_a_grade_is_added(self):
		make_grade("_Test-EG-1", "L1", None)
		frappe.db.set_value("Employee Grade", "_Test-EG-1", eg.CATEGORY, "_Test Typed Category")
		eg.add_categories()
		self.assertTrue(frappe.db.exists("Employee Category", "_Test Typed Category"))
		frappe.get_doc("Employee Grade", "_Test-EG-1").save()  # the link is valid

	def test_seed_does_not_recreate_deleted_category(self):
		# HR's deletions stand: the PDF list is seeded only on a site without categories
		frappe.get_doc({"doctype": "Employee Category", "employee_category": "_Test Gone"}).insert()
		frappe.delete_doc("Employee Category", "_Test Gone")
		eg.add_categories()
		self.assertFalse(frappe.db.exists("Employee Category", "_Test Gone"))

	def test_name_trimmed_and_unique(self):
		doc = frappe.get_doc({"doctype": "Employee Category", "employee_category": " _Test Cat "}).insert()
		self.assertEqual(doc.name, "_Test Cat")
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": "Employee Category", "employee_category": "_Test Cat"}).insert()

	def test_used_category_cannot_be_deleted(self):
		frappe.get_doc({"doctype": "Employee Category", "employee_category": "_Test Used"}).insert()
		make_grade("_Test-EG-1", "L2", None, **{eg.CATEGORY: "_Test Used"})
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("Employee Category", "_Test Used")

	def test_permissions(self):
		hr_manager = make_user("_test-sb-hrm@example.com", ["HR Manager"])
		hr_user = make_user("_test-sb-hru@example.com", ["HR User"])
		for doctype in ("Employee Category", "Employee Level", "Employee Band"):
			for ptype in ("read", "create", "write", "delete"):
				self.assertTrue(frappe.has_permission(doctype, ptype, user=hr_manager), (doctype, ptype))
			self.assertTrue(frappe.has_permission(doctype, "read", user=hr_user), doctype)
			for ptype in ("create", "write", "delete"):
				self.assertFalse(frappe.has_permission(doctype, ptype, user=hr_user), (doctype, ptype))

	def test_sidebar_category_after_sub_band(self):
		from frappe.desk.doctype.sidebar.sidebar import resolve_sidebar

		for name in frappe.get_all("Custom Sidebar", filters={"module": eg.SIDEBAR_MODULE}, pluck="name"):
			frappe.delete_doc("Custom Sidebar", name, force=True, ignore_permissions=True)
		eg.add_sub_band_to_sidebar()
		eg.add_sub_band_to_sidebar()
		frappe.clear_cache()
		labels = [item["label"] for item in resolve_sidebar(eg.SIDEBAR_MODULE, "Administrator").items]
		self.assertEqual(labels.count("Employee Category"), 1)
		grade = labels.index("Employee Grade")
		self.assertEqual(
			labels[grade + 1 : grade + 5], ["Sub Band", "Employee Category", "Employee Level", "Employee Band"]
		)


class TestEmployeeGradeFixes(TestCase):
	"""ClickUp 14yr2e597h6."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		eg.execute()

	def setUp(self):
		frappe.db.savepoint("grade_fix_test")
		self.addCleanup(frappe.db.rollback, save_point="grade_fix_test")

	def test_level_and_band_mandatory_on_new_grade(self):
		with self.assertRaises(eg.LevelBandRequiredError) as ctx:
			frappe.get_doc({"doctype": "Employee Grade", "__newname": "_Test-EG-NoLevel",
			                eg.SUB_BANDS: [{"sub_band": "A", "gross_amount": 1000}]}).insert()
		self.assertIn("needs a Level and its Band", str(ctx.exception))

	def test_level_and_band_mandatory_on_saved_grade(self):
		grade = make_grade("_Test-EG-1")
		grade.set(eg.LEVEL, None)
		with self.assertRaises(eg.LevelBandRequiredError):
			grade.save()

	def test_level_without_band_refused(self):
		level = test_level()
		frappe.db.set_value("Employee Level", level, "band", None)
		with self.assertRaises(eg.LevelBandRequiredError) as ctx:
			make_grade("_Test-EG-1", level)
		self.assertIn("has no Band", str(ctx.exception))

	def test_band_follows_level_on_save(self):
		level = test_level()
		grade = make_grade("_Test-EG-1", level)
		self.assertEqual(grade.get(eg.BAND), frappe.db.get_value("Employee Level", level, "band"))

	def test_fields_required_in_meta(self):
		meta = frappe.get_meta("Employee Grade")
		self.assertTrue(meta.get_field(eg.LEVEL).reqd)
		self.assertTrue(meta.get_field(eg.BAND).reqd)

	def test_used_level_reported_for_the_form(self):
		level = test_level()
		grade = make_grade("_Test-EG-1", level)
		self.assertEqual(eg.get_level_defaults(level)["used_by"], grade.name)  # new grade: duplicate
		self.assertNotIn("used_by", eg.get_level_defaults(level, grade.name))  # the grade itself: fine
		self.assertNotIn("used_by", eg.get_level_defaults(test_level()))  # unused level

	def test_duplicate_level_still_refused_on_save(self):
		level = test_level()
		make_grade("_Test-EG-1", level)
		with self.assertRaises(eg.DuplicateGradeLevelError):
			make_grade("_Test-EG-2", level, free=False)

	def test_duplicate_sub_band_still_refused_on_save(self):
		with self.assertRaises(eg.DuplicateSubBandError):
			frappe.get_doc({"doctype": "Employee Grade", "__newname": "_Test-EG-1", eg.LEVEL: test_level(),
			                **required_values(),
			                eg.SUB_BANDS: [{"sub_band": "A", "gross_amount": 1000},
			                               {"sub_band": "A", "gross_amount": 2000}]}).insert()

	def test_list_columns_and_filters(self):
		meta = frappe.get_meta("Employee Grade")
		for field in (eg.CATEGORY, eg.MIN_GROSS, eg.MAX_GROSS, eg.LEVEL, eg.BAND):
			df = meta.get_field(field)
			self.assertTrue(df.in_list_view, field)
			self.assertTrue(df.in_standard_filter, field)

	def test_list_script_hooked(self):
		self.assertIn("public/js/employee_grade_list.js", frappe.get_hooks("doctype_list_js")["Employee Grade"])


class TestGradeRequiredFields(TestCase):
	"""ClickUp 14yr2e59611: Employee Category and Minimum Gross mandatory; the category dropdown."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		eg.execute()

	def setUp(self):
		frappe.db.savepoint("grade_required_test")
		self.addCleanup(frappe.db.rollback, save_point="grade_required_test")

	def new_grade(self, **values):
		return frappe.get_doc({"doctype": "Employee Grade", "__newname": "_Test-EG-Req", eg.LEVEL: test_level(),
		                       eg.SUB_BANDS: [{"sub_band": "A", "gross_amount": 1000}], eg.STRUCTURE: any_structure(),
		                       **values})

	def test_fields_required_in_meta(self):
		meta = frappe.get_meta("Employee Grade")
		self.assertTrue(meta.get_field(eg.CATEGORY).reqd)
		self.assertTrue(meta.get_field(eg.MIN_GROSS).reqd)
		self.assertTrue(meta.get_field(eg.STRUCTURE).reqd)  # HRMS field, property setter
		self.assertFalse(meta.get_field(eg.MAX_GROSS).reqd)  # blank: no upper limit (L10)

	def test_category_required_on_new_grade(self):
		with self.assertRaises(eg.GradeFieldRequiredError) as ctx:
			self.new_grade(**{eg.MIN_GROSS: 1000}).insert()
		self.assertIn("Select an Employee Category", str(ctx.exception))

	def test_min_gross_required_on_new_grade(self):
		for value in (None, 0):
			with self.subTest(value=value), self.assertRaises(eg.GradeFieldRequiredError) as ctx:
				self.new_grade(**{eg.CATEGORY: test_category(), eg.MIN_GROSS: value}).insert()
			self.assertIn("Minimum Gross above zero", str(ctx.exception))

	def test_required_on_saved_grade(self):
		grade = make_grade("_Test-EG-1")
		for field, value in ((eg.CATEGORY, None), (eg.MIN_GROSS, 0), (eg.STRUCTURE, None)):
			with self.subTest(field=field):
				grade.reload()
				grade.set(field, value)
				with self.assertRaises(eg.GradeFieldRequiredError):
					grade.save()

	def test_structure_required_on_new_grade(self):
		with self.assertRaises(eg.GradeFieldRequiredError) as ctx:
			self.new_grade(**{eg.CATEGORY: test_category(), eg.MIN_GROSS: 1000, eg.STRUCTURE: None}).insert()
		self.assertIn("Select a Default Salary Structure", str(ctx.exception))

	def test_complete_grade_saved_without_max_gross(self):
		grade = self.new_grade(**{eg.CATEGORY: test_category(), eg.MIN_GROSS: 1000}).insert()
		self.assertFalse(grade.get(eg.MAX_GROSS))

	def test_dropdown_lists_every_category_used_ones_marked(self):
		free = test_category()
		used = test_category()
		grade = make_grade("_Test-EG-1", **{eg.CATEGORY: used})
		rows = eg.category_query("Employee Category", "", "name", 0, 10, {"grade": ""})
		names = [r[0] for r in rows]
		enabled = frappe.get_all("Employee Category", filters={"enabled": 1}, pluck="name")
		self.assertCountEqual(names, enabled)  # all of them, not a 10-row page
		self.assertGreater(len(names), 10)
		described = dict(rows)
		self.assertEqual(described[free], "")
		self.assertEqual(described[used], f"Used by grade {grade.name}")
		# the free ones first
		flags = [bool(r[1]) for r in rows]
		self.assertEqual(flags, sorted(flags))
		# its own grade: free
		self.assertEqual(dict(eg.category_query("Employee Category", used, "name", 0, 10, {"grade": grade.name}))[used], "")
		frappe.db.set_value("Employee Category", free, "enabled", 0)
		self.assertNotIn(free, [r[0] for r in eg.category_query("Employee Category", "", "name", 0, 10, {})])

	def test_category_owner_for_the_form(self):
		category = test_category()
		self.assertIsNone(eg.category_owner_of(category))
		grade = make_grade("_Test-EG-1", **{eg.CATEGORY: category})
		self.assertEqual(eg.category_owner_of(category), grade.name)
		self.assertIsNone(eg.category_owner_of(category, grade.name))
