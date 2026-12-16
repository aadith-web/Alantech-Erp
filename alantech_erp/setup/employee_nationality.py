"""Employee Nationality (Citizen) mandatory; Aadhaar and PAN mandatory for Indian nationals.

ClickUp: https://app.clickup.com/t/14yr2e57r7h (Nationality) and
https://app.clickup.com/t/14yr2e57r7k (Aadhaar / PAN); parent https://app.clickup.com/t/14yr2e56cak

- Custom field Nationality (alt_nationality, Link Country) on the Overview tab after Date of Birth.
- Form: marked mandatory (red *) for new and existing employees, so an employee is not saved from
  the form without it (public/js/employee.js).
- Server (Employee.validate): a new employee is refused without it (form, Data Import, API), and a
  saved Nationality cannot be cleared: "Citizen is required. Please select Nationality."
  Employees saved before this rule may still be saved by the system (promotion, transfer, user
  linking, org structure) until HR fills it; the form asks for it on the next edit.
- Ticked in the Employee import template (in_import_template).

Nationality India (validate_indian_ids):
- Aadhaar Number (alt_aadhaar_number, Overview tab after Nationality) and PAN Number (standard
  field, Salary tab) are mandatory: red * on the form (mandatory_depends_on) and refused on the
  server with "Aadhaar Number and PAN Number are required when Nationality is India. Missing: ...".
  Other nationalities: both optional.
- Checked for new employees and when Nationality, Aadhaar or PAN changes, so system saves of older
  records are not blocked.
- Format (any nationality, new or changed values): the Document module's rules
  (document_number.clean_number): Aadhaar 12 digits, not starting with 0 or 1, with a valid
  Verhoeff check digit, stored in groups of four like the documents ("2345 6789 0124"); PAN 5 letters (4th = holder type, e.g. P),
  4 digits, 1 letter, upper-cased, e.g. ABCPE1234F.
- Kept equal to the employee's Aadhaar / PAN documents (alantech/doctype/document/employee_numbers.py).
- Aadhaar unique across employees (any company, any status): "Aadhaar Number ... already belongs
  to <name> (<ID>)." Checked for new or changed values, like employee_validation's emails.

Nationality United Arab Emirates (validate_uae_ids, ClickUp https://app.clickup.com/t/14yr2e5945a),
the same way as Aadhaar for India:
- Emirates ID Number (alt_emirates_id, after Aadhaar Number) mandatory: red * on the form
  (mandatory_depends_on, saved employees) and refused on the server with "Emirates ID Number is
  required when Nationality is United Arab Emirates." Other nationalities: optional.
- Checked for new employees and when Nationality or Emirates ID changes; not on first creation
  (ignore_mandatory), like Aadhaar / PAN.
- Format (any nationality): the Document module's Emirates ID rule (document_number.clean_number):
  15 digits, 784 (UAE), a 4-digit year (19xx / 20xx), 7-digit sequence, Luhn check digit. Typed
  with or without hyphens, stored 784-1990-1234567-6 (hyphens added while typing on the form).
- Unique across employees; kept equal to the employee's Emirates ID documents (employee_numbers.py).

Shown on the form for that Nationality only: Aadhaar Number for India, Emirates ID Number for the
UAE (depends_on). A number saved before a Nationality change is kept, hidden, not cleared.

Hooked in hooks.py: Employee validate (validate_nationality, validate_indian_ids, validate_uae_ids)
and after_migrate (execute).
Tests skip the server check unless frappe.flags.alt_check_employee_required is set, like
employee_validation.validate_required_on_create.
"""

import re

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from alantech_erp.alantech.doctype.document.document_number import clean_number

FIELD = "alt_nationality"
INDIA = "India"
AADHAAR_FIELD = "alt_aadhaar_number"
PAN_FIELD = "pan_number"
INDIA_CONDITION = f"eval:doc.{FIELD} == '{INDIA}'"
# Aadhaar / PAN are mandatory for an Indian employee, but not on first creation (see validate_indian_ids)
INDIA_ON_EDIT = f"eval:doc.{FIELD} == '{INDIA}' && !doc.__islocal"
UAE = "United Arab Emirates"
EMIRATES_ID_FIELD = "alt_emirates_id"
UAE_ON_EDIT = f"eval:doc.{FIELD} == '{UAE}' && !doc.__islocal"
# Shown for that Nationality only: Aadhaar for India, Emirates ID for the UAE. A number saved
# before a Nationality change is kept (hidden), not cleared.
AADHAAR_SHOWN_WHEN = f"eval:doc.{FIELD} == '{INDIA}'"
EMIRATES_ID_SHOWN_WHEN = f"eval:doc.{FIELD} == '{UAE}'"
# Document module number format of each identity field (document_number.FORMATS)
ID_FORMATS = {AADHAAR_FIELD: "Aadhaar", PAN_FIELD: "PAN", EMIRATES_ID_FIELD: "Emirates ID"}
# unique across employees: label in the duplicate message
UNIQUE_IDS = {AADHAAR_FIELD: "Aadhaar Number", EMIRATES_ID_FIELD: "Emirates ID Number"}

CUSTOM_FIELDS = {
    "Employee": [
        {
            "fieldname": FIELD,
            "label": "Nationality",
            "fieldtype": "Link",
            "options": "Country",
            "insert_after": "date_of_birth",
            "description": "Country the employee is a citizen of.",
            "in_standard_filter": 1,
        },
        {
            "fieldname": AADHAAR_FIELD,
            "label": "Aadhaar Number",
            "fieldtype": "Data",
            "insert_after": FIELD,
            "depends_on": AADHAAR_SHOWN_WHEN,
            "mandatory_depends_on": INDIA_ON_EDIT,
            "description": "12 digits. Mandatory when Nationality is India.",
        },
        {
            "fieldname": EMIRATES_ID_FIELD,
            "label": "Emirates ID Number",
            "fieldtype": "Data",
            "insert_after": AADHAAR_FIELD,
            # not shown on the Employee form (Personal tab): the number lives on the employee's
            # Emirates ID documents, which still keep this field filled (employee_numbers.py)
            "hidden": 1,
            "depends_on": "",
            "mandatory_depends_on": "",
            "description": "15 digits starting with 784, e.g. 784-1990-1234567-6.",
        },
    ],
}


def execute():
    """after_migrate: the field, ticked in the Employee import template."""
    create_custom_fields(CUSTOM_FIELDS, update=True)
    for field in (FIELD, AADHAAR_FIELD, PAN_FIELD, EMIRATES_ID_FIELD):
        make_property_setter("Employee", field, "in_import_template", 1, "Check", validate_fields_for_doctype=False)
    make_property_setter(
        "Employee", PAN_FIELD, "mandatory_depends_on", INDIA_ON_EDIT, "Code", validate_fields_for_doctype=False
    )


def validate_nationality(doc, method=None):
    """Employee.validate: Nationality needed on a new employee. A saved employee is saved as it is
    (mandatory fields are not checked on edit)."""
    if frappe.flags.in_test and not frappe.flags.alt_check_employee_required:
        return
    # Employee Data Import: mandatory fields are not checked
    if frappe.flags.in_import:
        return
    if (doc.get(FIELD) or "").strip() or not doc.is_new():
        return
    frappe.throw(
        _("Citizen is required. Please select Nationality."),
        frappe.MandatoryError,
        title=_("Missing Fields"),
    )


class InvalidIdentityNumberError(frappe.ValidationError):
    pass


def format_aadhaar(value):
    """Aadhaar the way the Employee and the Aadhaar documents store it: "2345 6789 0124".
    Anything that is not 12 digits is left as typed (trimmed), for the format check to report."""
    digits = re.sub(r"[\s\-./]", "", value or "")
    if re.fullmatch(r"[0-9]{12}", digits):
        return f"{digits[:4]} {digits[4:8]} {digits[8:]}"
    return (value or "").strip()


def format_emirates_id(value):
    """Emirates ID the way the Employee and the Emirates ID documents store it: "784-1990-1234567-6".
    Anything that is not 15 digits is left as typed (trimmed), for the format check to report."""
    digits = re.sub(r"[\s\-./]", "", value or "")
    if re.fullmatch(r"[0-9]{15}", digits):
        return f"{digits[:3]}-{digits[3:7]}-{digits[7:14]}-{digits[14:]}"
    return (value or "").strip()


def format_identity_number(field, value):
    """How the Employee stores the number of this field."""
    if field == AADHAAR_FIELD:
        return format_aadhaar(value)
    if field == EMIRATES_ID_FIELD:
        return format_emirates_id(value)
    return value


def check_identity_number(field, value, employee=None):
    """Aadhaar / PAN / Emirates ID value for `employee`: the Document module's rules (Verhoeff /
    Luhn check digit, PAN holder letter), so a number accepted here is accepted on the documents
    too (alantech/doctype/document/employee_numbers.py keeps them equal); Aadhaar and Emirates ID
    unique."""
    fmt = ID_FORMATS[field]
    _value, error = clean_number(fmt, value, frappe._dict(number_format=fmt))
    if error:
        title = _("Invalid {0} Number").format(fmt)
        frappe.throw(error, InvalidIdentityNumberError, title=title)
    label = UNIQUE_IDS.get(field)
    if not label:
        return
    # stored formatted ("2345 6789 0124", "784-1990-1234567-6"); an older record may have digits only
    value = format_identity_number(field, value)
    compact = re.sub(r"[\s\-]", "", value)
    duplicate = frappe.db.get_value(
        "Employee",
        {field: ["in", [value, compact]], "name": ["!=", employee or ""]},
        ["name", "employee_name"],
        as_dict=True,
    )
    if duplicate:
        frappe.throw(
            _("{0} {1} already belongs to {2} ({3}).").format(
                _(label), frappe.bold(value), frappe.bold(duplicate.employee_name), duplicate.name
            ),
            frappe.DuplicateEntryError,
            title=_("Duplicate {0}").format(_(label)),
        )


def validate_indian_ids(doc, method=None):
    """Employee.validate: Aadhaar / PAN format, and both mandatory when Nationality is India."""
    aadhaar = format_aadhaar(doc.get(AADHAAR_FIELD))
    pan = (doc.get(PAN_FIELD) or "").strip().upper()
    doc.set(AADHAAR_FIELD, aadhaar or None)
    doc.set(PAN_FIELD, pan or None)
    # new or changed values only: an old malformed value does not block system saves
    changed = lambda field: doc.is_new() or doc.has_value_changed(field)  # noqa: E731
    for field in (AADHAAR_FIELD, PAN_FIELD):
        if doc.get(field) and changed(field):
            check_identity_number(field, doc.get(field), doc.name)

    if frappe.flags.in_test and not frappe.flags.alt_check_employee_required:
        return
    if doc.get(FIELD) != INDIA or doc.flags.ignore_mandatory:  # ignore_mandatory: first creation only
        return
    if not any(changed(f) for f in (FIELD, AADHAAR_FIELD, PAN_FIELD)):
        return
    meta = frappe.get_meta("Employee")
    missing = [_(meta.get_label(f)) for f in (AADHAAR_FIELD, PAN_FIELD) if not doc.get(f)]
    if missing:
        frappe.throw(
            _("Aadhaar Number and PAN Number are required when Nationality is India. Missing: {0}").format(
                ", ".join(frappe.bold(m) for m in missing)
            ),
            frappe.MandatoryError,
            title=_("Missing Fields"),
        )


def validate_uae_ids(doc, method=None):
    """Employee.validate: Emirates ID format, unique, and mandatory when Nationality is United Arab
    Emirates (ClickUp 14yr2e5945a), the same way as Aadhaar for India (validate_indian_ids)."""
    value = format_emirates_id(doc.get(EMIRATES_ID_FIELD))
    doc.set(EMIRATES_ID_FIELD, value or None)
    changed = lambda field: doc.is_new() or doc.has_value_changed(field)  # noqa: E731
    # new or changed values only: an old malformed value does not block system saves
    if value and changed(EMIRATES_ID_FIELD):
        check_identity_number(EMIRATES_ID_FIELD, value, doc.name)

    if frappe.flags.in_test and not frappe.flags.alt_check_employee_required:
        return
    if doc.get(FIELD) != UAE or doc.flags.ignore_mandatory:  # ignore_mandatory: first creation only
        return
    if not any(changed(f) for f in (FIELD, EMIRATES_ID_FIELD)):
        return
    if not value:
        frappe.throw(
            _("Emirates ID Number is required when Nationality is United Arab Emirates."),
            frappe.MandatoryError,
            title=_("Missing Fields"),
        )


# --- Passport (Personal tab: Passport Number, Date of Issue, Valid Up To, Place of Issue) --------
# Same number rules as the Passport documents (document_number.passport_rules: Indian Passport
# format for Indian nationals, else 6-9 letters / digits), unique across employees, and kept equal
# to the employee's Passport documents (alantech/doctype/document/employee_numbers.py).
PASSPORT_FIELD = "passport_number"


def check_passport_number(value, nationality=None, employee=None):
    """Stored value of a passport number for `employee`; throws on a wrong format or a number
    that belongs to another employee."""
    from alantech_erp.alantech.doctype.document.document_number import passport_rules

    value, error = clean_number(_("Passport"), value, passport_rules(nationality))
    if error:
        frappe.throw(error, InvalidIdentityNumberError, title=_("Invalid Passport Number"))
    if not value:
        return value
    compact = re.sub(r"[\s\-./]", "", value).upper()
    duplicate = frappe.db.get_value(
        "Employee",
        {PASSPORT_FIELD: ["in", list({value, compact})], "name": ["!=", employee or ""]},
        ["name", "employee_name"],
        as_dict=True,
    )
    if duplicate:
        frappe.throw(
            _("{0} {1} already belongs to {2} ({3}).").format(
                _("Passport Number"), frappe.bold(value), frappe.bold(duplicate.employee_name), duplicate.name
            ),
            frappe.DuplicateEntryError,
            title=_("Duplicate {0}").format(_("Passport Number")),
        )
    return value


def validate_passport(doc, method=None):
    """Employee.validate: Passport Number format (new or changed number, or changed Nationality)
    and unique; Date of Issue not in the future and before Valid Up To."""
    from frappe.utils import getdate, today

    value = re.sub(r"[\s\-./]", "", doc.get(PASSPORT_FIELD) or "").upper()
    doc.set(PASSPORT_FIELD, value or None)
    changed = doc.is_new() or doc.has_value_changed(PASSPORT_FIELD) or doc.has_value_changed(FIELD)
    if value and changed:
        check_passport_number(value, doc.get(FIELD), doc.name)

    issued, valid_upto = doc.get("date_of_issue"), doc.get("valid_upto")
    if issued and (doc.is_new() or doc.has_value_changed("date_of_issue")) and getdate(issued) > getdate(today()):
        frappe.throw(
            _("Passport Date of Issue {0} cannot be in the future.").format(frappe.format(issued, "Date")),
            title=_("Invalid Date of Issue"),
        )
    if issued and valid_upto and getdate(valid_upto) <= getdate(issued):
        frappe.throw(_("Passport Valid Up To must be after the Date of Issue."), title=_("Invalid Valid Up To"))
