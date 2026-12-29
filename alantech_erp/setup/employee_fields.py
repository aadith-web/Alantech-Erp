"""Custom fields on Employee: bank and family details, and the Documents section.
Employee Number as a column in the Employee and User lists.

Runs on every `bench migrate` (see after_migrate in hooks.py). Safe to re-run:
existing fields are updated, never duplicated.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

EMPLOYEE_FIELDS = {
    "Employee": [
        # Documents tab, after Personal (Details + Address & Contacts, see merge_details_and_personal_tabs):
        # list of this employee's documents
        {
            "fieldname": "alt_documents_tab",
            "label": "Documents",
            "fieldtype": "Tab Break",
            "insert_after": "place_of_issue",
        },
        {
            "fieldname": "alt_documents_section",
            "label": "",
            "fieldtype": "Section Break",
            "insert_after": "alt_documents_tab",
        },
        {
            "fieldname": "alt_documents_html",
            "label": "Documents",
            "fieldtype": "HTML",
            "insert_after": "alt_documents_section",
        },
        # Personal details tab
        {
            "fieldname": "alt_father_name",
            "label": "Father Name",
            "fieldtype": "Data",
            "insert_after": "marital_status",
        },
        # Salary / bank section, right after Bank A/C No.
        {
            "fieldname": "alt_bank_account_holder",
            "label": "Account Holder Name",
            "fieldtype": "Data",
            "insert_after": "bank_ac_no",
        },
        {
            "fieldname": "alt_ifsc_code",
            "label": "IFSC Code",
            "fieldtype": "Data",
            "length": 11,
            "insert_after": "alt_bank_account_holder",
        },
        {
            "fieldname": "alt_bank_account_type",
            "label": "Bank Account Type",
            "fieldtype": "Select",
            "options": "\nSavings\nCurrent",
            "insert_after": "alt_ifsc_code",
        },
        # Employment tab, after Branch. Employee Promotion's Location fetches it
        # (fixtures: Employee Promotion-location, fetch_from employee.custom_employee_location)
        {
            "fieldname": "custom_employee_location",
            "label": "Location",
            "fieldtype": "Link",
            "options": "Employee Location",
            "insert_after": "branch",
        },
    ],
    # copied from the linked Employee (see sync_user_employee_number)
    "User": [
        {
            "fieldname": "alt_employee_number",
            "label": "Employee Number",
            "fieldtype": "Data",
            "read_only": 1,
            "no_copy": 1,
            "in_list_view": 1,
            "in_standard_filter": 1,
            "insert_after": "username",
        },
    ],
}


def execute():
    create_custom_fields(EMPLOYEE_FIELDS, update=True)
    # Job Description back in the third column under Ref No (it had its own section for a while)
    if frappe.db.exists("Custom Field", "Employee-alt_job_description_section"):
        frappe.delete_doc("Custom Field", "Employee-alt_job_description_section", ignore_permissions=True)
    if frappe.db.get_value("Custom Field", "Employee-custom_job_description", "insert_after") != "custom_ref_no":
        frappe.db.set_value("Custom Field", "Employee-custom_job_description", "insert_after", "custom_ref_no")
        frappe.clear_cache(doctype="Employee")
    # Company Details, third row: Employee Number | Employment Type | Grade (Employment Type is a
    # custom field another app inserts after Department; moved to the middle column, under Reports to)
    if frappe.db.get_value("Custom Field", "Employee-employment_type", "insert_after") not in (None, "reports_to"):
        frappe.db.set_value("Custom Field", "Employee-employment_type", "insert_after", "reports_to")
        frappe.clear_cache(doctype="Employee")
    show_employee_number_in_list()
    # untick to add the employee without a user (employee_user.employee_before_insert)
    make_property_setter(
        "Employee", "create_user_automatically", "default", "1", "Text", validate_fields_for_doctype=False
    )
    # Mobile with a country code picker; numbers checked per country (employee_validation.validate_mobile_number)
    make_property_setter("Employee", "cell_number", "fieldtype", "Phone", "Select", validate_fields_for_doctype=False)
    make_property_setter("Employee", "cell_number", "options", "", "Text", validate_fields_for_doctype=False)
    merge_details_and_personal_tabs()
    # Status is not edited on the form: Active on create, then the list row actions and the Exit
    # rule set it (setup/employee_exit.py). Not shown on the form either: the form header's
    # indicator and the Employee list show it.
    make_property_setter("Employee", "status", "read_only", "1", "Check", validate_fields_for_doctype=False)
    make_property_setter("Employee", "status", "hidden", "1", "Check", validate_fields_for_doctype=False)


def merge_details_and_personal_tabs():
    """Details and Personal (ERPNext's "Address & Contacts", relabelled by hrms.setup) shown as one
    tab named Personal: the Personal tab break becomes a Contact Details section of the Details tab.
    hrms sets these only on install / its v16 patch, so re-applying here on every migrate wins."""
    for fieldname, prop, value, prop_type in (
        ("basic_details_tab", "label", "Personal", "Data"),
        ("contact_details", "fieldtype", "Section Break", "Select"),
        ("contact_details", "label", "Contact Details", "Data"),
        ("contact_details", "collapsible", "0", "Check"),
        # hrms's Documents table; documents are kept on the Documents tab (alt_documents_html)
        ("documents_section", "hidden", "1", "Check"),
        ("documents", "hidden", "1", "Check"),
    ):
        make_property_setter("Employee", fieldname, prop, value, prop_type, validate_fields_for_doctype=False)
    move_date_of_joining_to_joining_section()


def move_date_of_joining_to_joining_section():
    """Date of Joining shown on the Employment tab, first in the Joining section, not on Personal.
    Standard fields are ordered by the field_order property setter (made by hrms.setup)."""
    _move_after("date_of_joining", "employment_details")
    # Personal Details, first row: Marital Status | Father Name | Blood Group. Father Name
    # (alt_father_name) is a custom field inserted after Marital Status, so Blood Group goes
    # straight after Marital Status in the standard order and lands after Father Name.
    _move_after("blood_group", "marital_status")


def _move_after(fieldname, after):
    """Standard field `fieldname` straight after `after` in the Employee field_order property setter."""
    name = frappe.db.get_value("Property Setter", {"doc_type": "Employee", "property": "field_order"})
    if not name:
        return
    order = frappe.parse_json(frappe.db.get_value("Property Setter", name, "value"))
    if fieldname not in order or after not in order:
        return
    if order.index(fieldname) == order.index(after) + 1:
        return
    order.remove(fieldname)
    order.insert(order.index(after) + 1, fieldname)
    frappe.db.set_value("Property Setter", name, "value", frappe.as_json(order))
    frappe.clear_cache(doctype="Employee")
    # fill_user_employee_numbers() is not run here: Role Profile jobs started by this migrate
    # update the same users in parallel. Employee.on_update keeps the numbers in step.


def show_employee_number_in_list(doc=None, method=None):
    """Employee form and list: Employee Number shown, as a column and filter, and searchable in
    Employee links. Also HR Settings.on_update: with "Employee Naming By" = Naming Series, HRMS
    hides the field on every HR Settings save.

    Employee import template (https://app.clickup.com/t/14yr2e57mja): Employee Number is ticked by
    "Select Mandatory" but stays optional: a blank number gets the next E###
    (employee_validation.set_employee_number). Series stays mandatory; the blank template comes
    with it pre-filled HR-EMP- (setup/employee_import.py)."""
    make_property_setter(
        "Employee", "employee_number", "in_import_template", 1, "Check", validate_fields_for_doctype=False
    )
    make_property_setter("Employee", "employee_number", "hidden", 0, "Check", validate_fields_for_doctype=False)
    # unique and never changed once saved (employee_validation.py)
    make_property_setter("Employee", "employee_number", "set_only_once", 1, "Check", validate_fields_for_doctype=False)
    for prop in ("in_list_view", "in_standard_filter"):
        make_property_setter("Employee", "employee_number", prop, 1, "Check", validate_fields_for_doctype=False)
    search_fields = frappe.get_meta("Employee").search_fields or "employee_name"
    if "employee_number" not in [f.strip() for f in search_fields.split(",")]:
        make_property_setter(
            "Employee", None, "search_fields", f"{search_fields},employee_number", "Data", for_doctype=True
        )


def sync_user_employee_number(doc, method=None):
    """Employee.on_update: keep User.alt_employee_number equal to the linked employee's number."""
    before = doc.get_doc_before_save()
    old_user = before.user_id if before else None
    if old_user and old_user != doc.user_id:
        _set_user_employee_number(old_user)
    if doc.user_id:
        _set_user_employee_number(doc.user_id)


def clear_user_employee_number(doc, method=None):
    """Employee.on_trash: the user no longer shows the deleted employee's number."""
    if doc.user_id:
        _set_user_employee_number(doc.user_id, deleted=doc.name)


def _set_user_employee_number(user, deleted=None):
    """Number of the employee linked to the user; an Active one first, as an employee who left may
    still have the same user. Open User lists are told, as db.set_value does not do it."""
    current = frappe.db.get_value("User", user, ["name", "alt_employee_number"], as_dict=True)
    if not current:
        return
    linked = frappe.get_all(
        "Employee",
        filters={"user_id": user, "name": ["!=", deleted or ""]},
        fields=["employee_number", "status"],
        order_by="creation desc",
    )
    linked.sort(key=lambda e: e.status != "Active")
    number = linked[0].employee_number if linked else None
    if (current.alt_employee_number or None) == (number or None):
        return
    frappe.db.set_value("User", user, "alt_employee_number", number, update_modified=False)
    flags = frappe.flags
    if flags.in_import or flags.in_patch or flags.in_migrate or flags.in_install:
        return  # as Document.notify_update
    frappe.publish_realtime(
        "list_update", {"doctype": "User", "name": user, "user": frappe.session.user}, after_commit=True
    )


def fill_user_employee_numbers():
    """One-off (bench execute): users whose Employee Number is out of date."""
    frappe.db.sql(
        """update `tabUser` u join `tabEmployee` e on e.user_id = u.name
        set u.alt_employee_number = e.employee_number
        where not (u.alt_employee_number <=> e.employee_number)"""
    )
