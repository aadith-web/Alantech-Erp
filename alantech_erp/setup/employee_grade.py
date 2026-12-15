"""Employee Grade: Level, Band and a Sub Bands table with the gross amount of each sub band.

ClickUp 14yr2e586v1 (parent 14yr2e586v0, "Employee Grade, Sub Band & Salary Structure creation
from Employee form"). A grade such as L3-B3 has Level L3, Band B3 and five rows, Sub Band A to E,
each with its Gross Amount. The standard Default Salary Structure / Default Base Pay stay as they are.

Rules (Employee Grade.validate, so the form, Data Import and the API all obey them):
- Level and Band are Links to the Employee Level / Employee Band masters (L1 to L10, B1 to B10
  from the PDF; HR may add more). Each Level names its Band, and the grade's Band always
  follows the Level (L1-B1 ... L10-B10): read only, set on every save. No two grades have the
  same Level + Band. Picking a PDF Level on the form also sets Employee Category, Minimum and
  Maximum Gross and the Sub Bands A to E from the PDF (PDF_LEVELS, PDF_SUB_BANDS,
  `get_level_defaults`); HR may change them after. A new Level typed on the form as L<n>
  (e.g. L11) is created with Band B<n> (`create_level`).
- An Employee Category belongs to one grade only: no two grades have the same category (the
  form's dropdown marks the used ones, `category_query`).
- A new grade is named by its Grade Code, Level-Band (e.g. L11-B11; `before_insert`), so the
  form asks for no Name. A name given explicitly (Data Import ID, API __newname) is kept.
- Default Base Pay is always shown (HRMS shows it only after a Default Salary Structure).
- Sub Bands are required: at least one row on every grade (new or saved). A sub band appears
  once per grade, and every row has a Gross Amount above zero.
- Minimum Gross is not above Maximum Gross; a sub band outside the range only warns.

Grade data L1-B1 to L10-B10 from the PDF "Employee Grade, Level & Salary Band" Ver1 (ClickUp
14yr2e586v3): setup/data/employee_grades.csv, a Data Import file, loaded by the patch
patches/v16/employee_grades_from_pdf.py.

Sub Band master (ClickUp 14yr2e586v2): A to E, listed in the HR Setup sidebar > Masters after
Employee Grade (`add_sub_band_to_sidebar`).

Employee Category master: Employee Category on the grade is a Link to it, not typed text. Seeded
with the ten categories of the PDF on a site without categories; a category already typed on a
grade is added to the master too, so existing grades stay valid. Listed after Sub Band.

Employee Level / Employee Band masters: seeded with L1-B1 to L10-B10 on a site without levels;
a level or band already on a grade is added too. Listed after Employee Category.

ClickUp 14yr2e597h6 (Employee Grade testing fixes):
- Level and Band are mandatory: a grade (new or saved, form, Data Import or API) is refused without
  them, "Select a Level: an Employee Grade needs a Level and its Band." (`validate_level_band`).
- Duplicates are shown on the form as soon as they are picked, without Save (employee_grade.js): a
  Level another grade already has (`get_level_defaults` returns `used_by`) and a Sub Band already in
  another row. The server still refuses both on save.
- List: Employee Category, Minimum Gross and Maximum Gross are list columns and list filters
  (decision: the grade has no single gross amount, so its gross range). Each list row has a delete
  icon with a confirmation (employee_grade_list.js), as each Sub Bands row does on the form
  (grid_row_views.js / drawer_table_cards.js option `row_delete`).

ClickUp 14yr2e59611 (Add employee grade - make the fields mandatory):
- Employee Category and Minimum Gross are mandatory too (decision with the product owner; Maximum
  Gross stays optional: blank is "no upper limit", e.g. L10): `validate_required_fields`.
- Employee Category dropdown lists every enabled category; one already on another grade shows
  "Used by grade L3-B3" and is refused at once on the form (`category_owner_of`), still on save by
  `validate_unique_category` (one category per grade). Before, the used ones were hidden, so the
  dropdown was empty once every category had a grade.
- Default Salary Structure (HRMS field) is mandatory too (follow-up on the task): property setter
  reqd (`require_salary_structure`, HRMS JSON untouched) and `validate_required_fields`; a new grade
  on the form starts with the "Default Salary Structure" (setup/default_salary_structure.py).
- Form (employee_grade.js): Close button, the Linked HR Workflows panel replaced by a small
  Connections button, delete confirmation at once and back to the list without a page reload.

Hooked in hooks.py: after_migrate `execute` (custom fields, Sub Band A to E on a site without sub
bands, sidebar) and doc_events Employee Grade validate. `get_gross_amount` is for the Create Salary Structure popup.
"""

import re

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

LEVEL, BAND, SUB_BANDS = "alt_level", "alt_band", "alt_sub_bands"
STRUCTURE = "default_salary_structure"  # HRMS field
CATEGORY, MIN_GROSS, MAX_GROSS = "alt_employee_category", "alt_min_gross", "alt_max_gross"
DEFAULT_SUB_BANDS = ("A", "B", "C", "D", "E")
# PDF "Employee Grade, Level & Salary Band" Ver1, section 2: Level -> (Band, Employee category,
# Minimum Gross, Maximum Gross); L10 is "1,20,000 onwards", no upper limit (0)
PDF_LEVELS = {
	"L1": ("B1", "Trainee / Support Staff", 16000, 18000),
	"L2": ("B2", "Operator / Skilled Technician", 18000, 22000),
	"L3": ("B3", "Junior Executive / Junior Engineer", 20000, 28000),
	"L4": ("B4", "Executive / Engineer", 25000, 35000),
	"L5": ("B5", "Senior Engineer / Senior Executive / Supervisor", 30000, 45000),
	"L6": ("B6", "Assistant Manager / Section Manager", 40000, 60000),
	"L7": ("B7", "Manager / Department Manager", 50000, 75000),
	"L8": ("B8", "Senior Manager / Functional Head", 60000, 80000),
	"L9": ("B9", "General Manager / Business Head", 75000, 120000),
	"L10": ("B10", "Director / Top Management", 120000, 0),
}
DEFAULT_CATEGORIES = tuple(row[1] for row in PDF_LEVELS.values())
# PDF section 3, "Sub Bands within each level": Gross Amount of Sub Bands A to E (L10 E: 2,00,000+)
PDF_SUB_BANDS = {
	"L1": (16000, 16500, 17000, 17500, 18000),
	"L2": (18000, 19000, 20000, 21000, 22000),
	"L3": (20000, 22000, 24000, 26000, 28000),
	"L4": (25000, 27500, 30000, 32500, 35000),
	"L5": (30000, 33750, 37500, 41250, 45000),
	"L6": (40000, 45000, 50000, 55000, 60000),
	"L7": (50000, 56250, 62500, 68750, 75000),
	"L8": (60000, 65000, 70000, 75000, 80000),
	"L9": (75000, 86250, 97500, 108750, 120000),
	"L10": (120000, 140000, 160000, 180000, 200000),
}

CUSTOM_FIELDS = {
	"Employee Grade": [
		{
			"fieldname": "alt_band_section",
			"fieldtype": "Section Break",
			"label": "Level & Band",
			"insert_after": "default_base_pay",
		},
		{
			"fieldname": LEVEL,
			"fieldtype": "Link",
			"options": "Employee Level",
			"label": "Level",
			"reqd": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": "alt_band_section",
			"description": "",
		},
		{
			"fieldname": CATEGORY,
			"fieldtype": "Link",
			"options": "Employee Category",
			"label": "Employee Category",
			"reqd": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": LEVEL,
			"description": "e.g. Junior Executive / Junior Engineer",
		},
		{"fieldname": "alt_band_column", "fieldtype": "Column Break", "insert_after": CATEGORY},
		{
			"fieldname": BAND,
			"fieldtype": "Link",
			"options": "Employee Band",
			"fetch_from": f"{LEVEL}.band",
			"label": "Band",
			"reqd": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": "alt_band_column",
			"read_only": 1,
			"description": "Follows the Level: L1-B1 to L10-B10.",
		},
		{
			"fieldname": MIN_GROSS,
			"fieldtype": "Currency",
			"label": "Minimum Gross",
			"non_negative": 1,
			"reqd": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": BAND,
			"description": "Monthly gross salary range of the grade.",
		},
		{
			"fieldname": MAX_GROSS,
			"fieldtype": "Currency",
			"label": "Maximum Gross",
			"non_negative": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
			"insert_after": MIN_GROSS,
			"description": "Leave blank for no upper limit (e.g. L10: 1,20,000 onwards).",
		},
		{
			"fieldname": "alt_sub_bands_section",
			"fieldtype": "Section Break",
			"label": "Sub Bands",
			"insert_after": MAX_GROSS,
		},
		{
			"fieldname": SUB_BANDS,
			"fieldtype": "Table",
			"label": "Sub Bands",
			"options": "Employee Grade Sub Band",
			"reqd": 1,
			"insert_after": "alt_sub_bands_section",
			"description": "Gross Amount of each sub band of this grade (e.g. A to E).",
		},
	]
}


class DuplicateGradeLevelError(frappe.ValidationError):
	pass


class LevelBandRequiredError(frappe.ValidationError):
	pass


class DuplicateCategoryError(frappe.ValidationError):
	pass


class GradeFieldRequiredError(frappe.ValidationError):
	pass


class DuplicateSubBandError(frappe.ValidationError):
	pass


class InvalidGrossAmountError(frappe.ValidationError):
	pass


class NoSubBandsError(frappe.ValidationError):
	pass


def before_insert(doc, method=None):
	"""Employee Grade.before_insert (Frappe names the record right after): no name given, so it
	is the Grade Code, Level-Band (e.g. L11-B11)."""
	if (doc.get("__newname") or "").strip():
		return
	level = (doc.get(LEVEL) or "").strip()
	band = frappe.db.get_value("Employee Level", level, "band") if level else None
	if not (level and band):
		frappe.throw(_("Select a Level: the grade is named after its Level and Band (e.g. L11-B11)."), title=_("Level Required"))
	doc.set("__newname", f"{level}-{band}")


def validate(doc, method=None):
	"""Employee Grade.validate."""
	level = (doc.get(LEVEL) or "").strip()
	doc.set(LEVEL, level)
	# Band follows the Level (its Employee Level record: L1 -> B1 ...); no Level, no Band. An
	# unknown Level is refused by the Link itself.
	doc.set(BAND, (frappe.db.get_value("Employee Level", level, "band") if level else None) or None)
	validate_level_band(doc)
	validate_required_fields(doc)
	validate_unique_level_band(doc)
	validate_unique_category(doc)
	validate_sub_bands(doc)
	validate_gross_range(doc)


def validate_level_band(doc):
	"""Level and Band are mandatory (ClickUp 14yr2e597h6). The Band comes from the Level."""
	if not doc.get(LEVEL):
		frappe.throw(
			_("Select a Level: an Employee Grade needs a Level and its Band."),
			LevelBandRequiredError,
			title=_("Level and Band Required"),
		)
	if not doc.get(BAND):
		frappe.throw(
			_("Level {0} has no Band. Set its Band in Employee Level {0}, then save the grade.").format(
				frappe.bold(doc.get(LEVEL))
			),
			LevelBandRequiredError,
			title=_("Level and Band Required"),
		)


def validate_required_fields(doc):
	"""Employee Category, Minimum Gross and Default Salary Structure are mandatory (ClickUp 14yr2e59611)."""
	if not (doc.get(CATEGORY) or "").strip():
		frappe.throw(
			_("Select an Employee Category for the grade."),
			GradeFieldRequiredError,
			title=_("Employee Category Required"),
		)
	if flt(doc.get(MIN_GROSS)) <= 0:
		frappe.throw(
			_("Enter a Minimum Gross above zero (the lowest monthly gross of the grade)."),
			GradeFieldRequiredError,
			title=_("Minimum Gross Required"),
		)
	# ignore_mandatory: only the PDF grades loader on a site with no salary structure yet
	# (patches/v16/employee_grades_from_pdf.py); the default structure patch sets it after
	if not doc.get(STRUCTURE) and not doc.flags.ignore_mandatory:
		frappe.throw(
			_("Select a Default Salary Structure for the grade (used when a salary structure is created for its employees)."),
			GradeFieldRequiredError,
			title=_("Default Salary Structure Required"),
		)


def level_owner(level, grade=None):
	"""The grade (other than `grade`) that already has `level`, or None."""
	if not level:
		return None
	return frappe.db.get_value("Employee Grade", {LEVEL: level, "name": ["!=", grade or ""]}, "name")


def validate_unique_level_band(doc):
	level, band = doc.get(LEVEL), doc.get(BAND)
	if not level and not band:
		return
	other = frappe.db.get_value(
		"Employee Grade", {LEVEL: level, BAND: band, "name": ["!=", doc.name or ""]}, "name"
	)
	if other:
		frappe.throw(
			_("Level {0} and Band {1} are already used by grade {2}.").format(
				frappe.bold(level or "-"), frappe.bold(band or "-"), frappe.bold(other)
			),
			DuplicateGradeLevelError,
			title=_("Duplicate Level and Band"),
		)


def category_owner(category, grade=None):
	"""The grade (other than `grade`) that already has `category`, or None."""
	if not category:
		return None
	return frappe.db.get_value(
		"Employee Grade", {CATEGORY: category, "name": ["!=", grade or ""]}, "name"
	)


def validate_unique_category(doc):
	other = category_owner(doc.get(CATEGORY), doc.name)
	if other:
		frappe.throw(
			_("Employee Category {0} already belongs to grade {1}. A category can be on one grade only.").format(
				frappe.bold(doc.get(CATEGORY)), frappe.bold(other)
			),
			DuplicateCategoryError,
			title=_("Category Already Used"),
		)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def category_query(doctype, txt, searchfield, start, page_len, filters, **kwargs):
	"""Employee Category dropdown on the grade: every enabled category, the free ones first; one
	that another grade has is described "Used by grade L3-B3" (picking it is refused, one category
	per grade). filters: {"grade": the open grade's name (its own category counts as free)}.
	Before ClickUp 14yr2e59611 the used ones were hidden, so the list was empty once every
	category had a grade."""
	grade = (filters or {}).get("grade") or ""
	owners = dict(
		frappe.get_all(
			"Employee Grade",
			filters={CATEGORY: ["is", "set"], "name": ["!=", grade]},
			fields=[CATEGORY, "name"],
			as_list=True,
		)
	)
	names = frappe.get_list(
		"Employee Category",
		filters={"enabled": 1},
		or_filters={"name": ["like", f"%{txt}%"]} if txt else None,
		pluck="name",
		order_by="name asc",
		limit_page_length=0,
	)
	rows = [(name, _("Used by grade {0}").format(owners[name]) if name in owners else "") for name in names]
	rows.sort(key=lambda row: bool(row[1]))  # free first, each part in name order
	# a short master: all of them, not Frappe's 10 a page (the dropdown has no "more")
	return rows


@frappe.whitelist()
def category_owner_of(category, grade=None):
	"""The grade (other than `grade`) that already has `category`, for the form's inline check."""
	frappe.has_permission("Employee Grade", "read", throw=True)
	return category_owner(category, grade)


def validate_sub_bands(doc):
	if not doc.get(SUB_BANDS):
		frappe.throw(
			_("Add at least one Sub Band with its Gross Amount (e.g. A to E)."),
			NoSubBandsError,
			title=_("Sub Bands Required"),
		)
	seen = {}
	for row in doc.get(SUB_BANDS) or []:
		if row.sub_band in seen:
			frappe.throw(
				_("Sub Band {0} is in rows {1} and {2}. Keep one row per sub band.").format(
					frappe.bold(row.sub_band), seen[row.sub_band], row.idx
				),
				DuplicateSubBandError,
				title=_("Duplicate Sub Band"),
			)
		seen[row.sub_band] = row.idx
		if flt(row.gross_amount) <= 0:
			frappe.throw(
				_("Row {0}: enter a Gross Amount above zero for Sub Band {1}.").format(
					row.idx, frappe.bold(row.sub_band)
				),
				InvalidGrossAmountError,
				title=_("Invalid Gross Amount"),
			)


class InvalidGrossRangeError(frappe.ValidationError):
	pass


def validate_gross_range(doc):
	"""Minimum Gross not above Maximum Gross; a sub band outside the range is only a warning
	(HR may pay a sub band above the published range, e.g. L10 E 2,00,000+)."""
	low, high = flt(doc.get(MIN_GROSS)), flt(doc.get(MAX_GROSS))
	if low and high and low > high:
		frappe.throw(
			_("Minimum Gross {0} is above Maximum Gross {1}.").format(
				frappe.bold(frappe.format_value(low, "Currency")), frappe.bold(frappe.format_value(high, "Currency"))
			),
			InvalidGrossRangeError,
			title=_("Invalid Gross Range"),
		)
	outside = [
		row.sub_band
		for row in doc.get(SUB_BANDS) or []
		if (low and flt(row.gross_amount) < low) or (high and flt(row.gross_amount) > high)
	]
	if outside:
		frappe.msgprint(
			_("Gross Amount of Sub Band {0} is outside the grade range.").format(", ".join(outside)),
			title=_("Check Gross Amounts"),
			indicator="orange",
		)


@frappe.whitelist()
def get_level_defaults(level, grade=None):
	"""The Band of `level` (Employee Level); `used_by` when another grade already has the level
	(nothing else then). For a PDF level also its Employee Category, Minimum
	and Maximum Gross and Sub Bands A to E with their Gross Amount, for the form. A category or
	sub band the master no longer has enabled, or a category another grade already has (`grade`:
	the open grade), is left out."""
	frappe.has_permission("Employee Grade", "read", throw=True)
	if not level or not frappe.db.exists("Employee Level", level):
		return None
	band = frappe.db.get_value("Employee Level", level, "band")
	used_by = level_owner(level, grade)
	if used_by:  # the form shows this at once and clears the Level (ClickUp 14yr2e597h6)
		return {BAND: band, "used_by": used_by}
	if level not in PDF_LEVELS:  # a level HR added: no PDF figures
		return {BAND: band}
	_pdf_band, category, low, high = PDF_LEVELS[level]
	if not frappe.db.get_value("Employee Category", {"name": category, "enabled": 1}) or category_owner(
		category, grade
	):
		category = None
	enabled = set(frappe.get_all("Sub Band", filters={"enabled": 1}, pluck="name"))
	sub_bands = [
		{"sub_band": sub_band, "gross_amount": amount}
		for sub_band, amount in zip(DEFAULT_SUB_BANDS, PDF_SUB_BANDS[level])
		if sub_band in enabled
	]
	return {BAND: band, CATEGORY: category, MIN_GROSS: low, MAX_GROSS: high, SUB_BANDS: sub_bands}


MAX_LEVELS = 500


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def level_band_query(doctype, txt, searchfield, start, page_len, filters, **kwargs):
	"""Link dropdown of Employee Level / Employee Band (hooks standard_queries) in their Order:
	L1, L2 ... L10, not Frappe's text order (L1, L10, L2). Levels show their band."""
	if doctype not in ("Employee Level", "Employee Band"):
		return []
	fields = ["name", "band"] if doctype == "Employee Level" else ["name"]
	or_filters = {"name": ["like", f"%{txt}%"]} if txt else None
	return frappe.get_list(
		doctype,
		filters=filters,
		or_filters=or_filters,
		fields=fields,
		order_by="sort_order asc, name asc",
		# short masters: all of them, not Frappe's 10 a page (the dropdown has no "more", so
		# L11 and later were never shown)
		limit_start=0,
		limit_page_length=MAX_LEVELS,
		as_list=True,
	)


LEVEL_NAME = re.compile(r"^\s*[lL]\s*(\d+)\s*$")


@frappe.whitelist(methods=["POST"])
def create_level(level):
	"""A Level typed on the Employee Grade form that the master does not have yet: "L11" (any
	case) becomes Employee Level L11 with Band B11, both created when missing. Returns the
	level's name, band and enabled flag (also when it already existed), so the form needs no
	second call. Other names need the Employee Level form, where HR picks their band."""
	frappe.has_permission("Employee Level", "create", throw=True)
	match = LEVEL_NAME.match(level or "")
	if not match:
		frappe.throw(
			_("Type a Level as L followed by its number (e.g. L11), or create it in Employee Level to choose its Band."),
			title=_("New Level"),
		)
	name = f"L{int(match.group(1))}"
	existing = frappe.db.get_value("Employee Level", name, ["name", "band", "enabled"], as_dict=True)
	if existing:
		return existing
	# the band (B<n>, created when new) is set by Employee Level.validate
	level_doc = frappe.get_doc({"doctype": "Employee Level", "level": name}).insert()
	return {"name": name, "band": level_doc.band, "enabled": 1, "created": 1}


@frappe.whitelist()
def get_gross_amount(grade, sub_band):
	"""Gross Amount of `sub_band` on `grade`, or None when the grade has no such row."""
	frappe.has_permission("Employee Grade", "read", doc=grade, throw=True)
	return frappe.db.get_value(
		"Employee Grade Sub Band",
		{"parenttype": "Employee Grade", "parent": grade, "parentfield": SUB_BANDS, "sub_band": sub_band},
		"gross_amount",
	)


# ---------------------------------------------------------------------- after_migrate
def execute():
	add_categories()  # before the fields become Links: the grades' values must exist
	add_levels_and_bands()
	create_custom_fields(CUSTOM_FIELDS, update=True)
	# only on a site with no sub bands yet: HR may rename, disable, delete or add them later
	if not frappe.db.count("Sub Band"):
		for sub_band in DEFAULT_SUB_BANDS:
			frappe.get_doc({"doctype": "Sub Band", "sub_band": sub_band}).insert(ignore_permissions=True)
	add_sub_band_to_sidebar()
	show_base_pay()
	require_salary_structure()


def require_salary_structure():
	"""Default Salary Structure mandatory on Employee Grade (ClickUp 14yr2e59611), as a property
	setter: the HRMS field stays as it is."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter("Employee Grade", STRUCTURE, "reqd", 1, "Check", validate_fields_for_doctype=False)


def show_base_pay():
	"""Default Base Pay always on the form (HRMS: depends_on default_salary_structure)."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(
		"Employee Grade", "default_base_pay", "depends_on", "", "Data", validate_fields_for_doctype=False
	)


def add_levels_and_bands():
	"""L1-B1 to L10-B10 (PDF) on a site without levels (HR may rename, disable, delete or add
	them later), and every level / band already on a grade, so no grade links to a missing one."""
	if not (frappe.db.table_exists("Employee Level") and frappe.db.table_exists("Employee Band")):
		return

	def band(name):
		if name and not frappe.db.exists("Employee Band", name):
			frappe.get_doc({"doctype": "Employee Band", "band": name}).insert(ignore_permissions=True)
		return name

	def level(name, band_name):
		if name and band_name and not frappe.db.exists("Employee Level", name):
			band(band_name)
			frappe.get_doc({"doctype": "Employee Level", "level": name, "band": band_name}).insert(
				ignore_permissions=True
			)

	if not frappe.db.count("Employee Level"):
		for name, row in PDF_LEVELS.items():
			level(name, row[0])
	if frappe.db.has_column("Employee Grade", LEVEL):
		for row in frappe.get_all("Employee Grade", fields=[LEVEL, BAND], filters={LEVEL: ["is", "set"]}):
			pdf_band = PDF_LEVELS.get(row[LEVEL], (None,))[0]
			level(row[LEVEL].strip(), (row[BAND] or pdf_band or "").strip())
			band((row[BAND] or "").strip())


def add_categories():
	"""The ten PDF categories on a site without categories (HR may rename, disable, delete or add
	them later), and every category already on a grade, so no grade links to a missing one."""
	if not frappe.db.table_exists("Employee Category"):
		return
	wanted = [] if frappe.db.count("Employee Category") else list(DEFAULT_CATEGORIES)
	if frappe.db.has_column("Employee Grade", CATEGORY):
		wanted += frappe.get_all(
			"Employee Grade", filters={CATEGORY: ["is", "set"]}, pluck=CATEGORY, distinct=True
		)
	for category in dict.fromkeys(c.strip() for c in wanted if c and c.strip()):
		if not frappe.db.exists("Employee Category", category):
			frappe.get_doc({"doctype": "Employee Category", "employee_category": category}).insert(
				ignore_permissions=True
			)


# HR Setup sidebar > Masters: Sub Band right after Employee Grade (ClickUp 14yr2e586v2)
SIDEBAR_MODULE = "HR Setup"
SUB_BAND_ITEM = {"type": "Link", "link_type": "DocType", "link_to": "Sub Band", "label": "Sub Band", "child": 1}
CATEGORY_ITEM = {
	"type": "Link", "link_type": "DocType", "link_to": "Employee Category", "label": "Employee Category", "child": 1,
}
# (item, the doctype it follows)
LEVEL_ITEM = {"type": "Link", "link_type": "DocType", "link_to": "Employee Level", "label": "Employee Level", "child": 1}
BAND_ITEM = {"type": "Link", "link_type": "DocType", "link_to": "Employee Band", "label": "Employee Band", "child": 1}
MASTER_ITEMS = (
	(SUB_BAND_ITEM, "Employee Grade"),
	(CATEGORY_ITEM, "Sub Band"),
	(LEVEL_ITEM, "Employee Category"),
	(BAND_ITEM, "Employee Level"),
)


def add_sub_band_to_sidebar():
	"""Site layer (Custom Sidebar) of HR Setup. With no site layer yet, one is written that keeps
	the HRMS order and puts Sub Band after Employee Grade and Employee Category after Sub Band.
	In a site layer HR already arranged, each missing item is inserted after the row it follows
	(appended when that row is not in the layer); an item it already names (also hidden by HR)
	is not touched."""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import _save_customization, get_customization
	from frappe.desk.doctype.sidebar.sidebar import LINKED_IDENTITY_FIELDS, is_linked, item_key

	if not frappe.db.exists("Sidebar", SIDEBAR_MODULE):
		return
	layer = get_customization(SIDEBAR_MODULE, None)
	if layer:
		for master, after in MASTER_ITEMS:
			insert_site_item(master, after)
		return

	rows = []
	for item in frappe.get_doc("Sidebar", SIDEBAR_MODULE).items:
		if is_linked(item):
			row = {field: item.get(field) for field in LINKED_IDENTITY_FIELDS}
		else:
			row = {"key": item_key(item)}
		rows.append({**row, "child": item.child})
	for master, after in MASTER_ITEMS:
		pos = next(
			(i for i, row in enumerate(rows) if row.get("link_type") == "DocType" and row.get("link_to") == after),
			None,
		)
		row = {**master, "added": 1}
		rows.insert(pos + 1, row) if pos is not None else rows.append(row)
	_save_customization(SIDEBAR_MODULE, rows, user=None)


def insert_site_item(item, after):
	"""`item` into the existing site layer, right after the row linking `after` (appended when
	there is none), like frappe's add_site_sidebar_item; an item already there is skipped."""
	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_customization
	from frappe.desk.doctype.sidebar.sidebar import item_key

	doc = frappe.get_doc("Custom Sidebar", get_customization(SIDEBAR_MODULE, None).name)
	if any(item_key(row) == item_key(item) for row in doc.sidebar_items):
		return
	new = doc.append("sidebar_items", {**item, "added": 1})
	pos = next(
		(i for i, row in enumerate(doc.sidebar_items) if row.link_type == "DocType" and row.link_to == after),
		None,
	)
	if pos is not None:
		doc.sidebar_items.remove(new)
		doc.sidebar_items.insert(pos + 1, new)
		for idx, row in enumerate(doc.sidebar_items, start=1):
			row.idx = idx
	doc.save(ignore_permissions=True)
