"""Employee list: Uniform Status & Kit column and filter, status count cards.

Each employee's uniform state is kept on the Employee (read-only custom fields, section "Uniform" on
the Employment tab), so the list can show, filter and sort by it like any other field:

- Uniform Status: Not Issued | Issued | Due for Reissue
- the latest submitted Employee Uniform Issue, its pieces, size(s), kit ("2x Safety Shirt, ...")
- Reissue Due Date = that issue's date + Uniform Issue Settings > Reissue After (Months); 0 = never due

Only Regular issues (the yearly issue) count: a reissue of a damaged item (Source Reissue Request /
Direct, ClickUp 14yr2e590xt) does not restart the cycle.

Kept in step by: Employee Uniform Issue on_submit / on_cancel (hooks.py), Uniform Issue Settings
on_update (all employees), daily (Issued -> Due for Reissue once the date comes), and every migrate
(execute, all employees).
"""

from collections import Counter

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import add_months, cint, flt, getdate, today

NOT_ISSUED, ISSUED, DUE = "Not Issued", "Issued", "Due for Reissue"
STATUS_FIELDS = ("alt_uniform_status", "alt_uniform_issue", "alt_uniform_issue_date", "alt_uniform_qty",
                 "alt_uniform_size", "alt_uniform_kit", "alt_uniform_due_date")

FIELDS = {
    "Employee": [
        {"fieldname": "alt_uniform_section", "label": "Uniform", "fieldtype": "Section Break",
         "insert_after": "date_of_retirement", "collapsible": 1},
        {"fieldname": "alt_uniform_status", "label": "Uniform Status", "fieldtype": "Select",
         "options": f"{NOT_ISSUED}\n{ISSUED}\n{DUE}", "default": NOT_ISSUED, "read_only": 1, "no_copy": 1,
         "in_standard_filter": 1, "insert_after": "alt_uniform_section"},
        {"fieldname": "alt_uniform_issue", "label": "Latest Uniform Issue", "fieldtype": "Link",
         "options": "Employee Uniform Issue", "read_only": 1, "no_copy": 1, "insert_after": "alt_uniform_status"},
        # its date: the Employee list's row menu offers Request Uniform Reissue within Uniform Issue
        # Settings > Reissue Deduction Days of it, Issue Uniform after (ClickUp 14yr2e590xt)
        {"fieldname": "alt_uniform_issue_date", "label": "Latest Uniform Issue Date", "fieldtype": "Date",
         "read_only": 1, "no_copy": 1, "insert_after": "alt_uniform_issue"},
        {"fieldname": "alt_uniform_due_date", "label": "Reissue Due Date", "fieldtype": "Date", "read_only": 1,
         "no_copy": 1, "insert_after": "alt_uniform_issue_date"},
        {"fieldname": "alt_uniform_cb", "fieldtype": "Column Break", "insert_after": "alt_uniform_due_date"},
        {"fieldname": "alt_uniform_qty", "label": "Uniform Pieces", "fieldtype": "Float", "read_only": 1,
         "no_copy": 1, "insert_after": "alt_uniform_cb"},
        {"fieldname": "alt_uniform_size", "label": "Uniform Size", "fieldtype": "Data", "read_only": 1,
         "no_copy": 1, "insert_after": "alt_uniform_qty"},
        {"fieldname": "alt_uniform_kit", "label": "Uniform Kit", "fieldtype": "Small Text", "read_only": 1,
         "no_copy": 1, "insert_after": "alt_uniform_size"},
    ],
}


def execute():
    create_custom_fields(FIELDS, update=True)
    refresh_all()


def reissue_months():
    return max(cint(frappe.db.get_single_value("Uniform Issue Settings", "uniform_reissue_months")), 0)


def compute(employee, months=None):
    """The uniform state of one employee, from their latest submitted uniform issue."""
    months = reissue_months() if months is None else months
    # Regular, or no source stored (an issue written before the field, or straight to the database)
    issue = next(iter(frappe.get_all(
        "Employee Uniform Issue", filters={"employee": employee, "docstatus": 1},
        or_filters=[["source", "=", "Regular"], ["source", "is", "not set"]],
        fields=["name", "issue_date"], order_by="issue_date desc, creation desc", limit=1,
    )), None)
    if not issue:
        return {"alt_uniform_status": NOT_ISSUED, "alt_uniform_issue": None, "alt_uniform_issue_date": None,
                "alt_uniform_qty": 0,
                "alt_uniform_size": None, "alt_uniform_kit": None, "alt_uniform_due_date": None}

    rows = frappe.get_all("Employee Uniform Issue Item", filters={"parent": issue.name},
                          fields=["item_code", "item_name", "size", "qty"], order_by="idx")
    qty, sizes, kit = 0, [], {}
    for row in rows:
        qty += flt(row.qty)
        if row.size and row.size not in sizes:
            sizes.append(row.size)
        name = row.item_name or row.item_code
        kit[name] = kit.get(name, 0) + flt(row.qty)
    due = add_months(issue.issue_date, months) if months else None
    return {
        "alt_uniform_status": DUE if due and getdate(due) <= getdate(today()) else ISSUED,
        "alt_uniform_issue": issue.name,
        "alt_uniform_issue_date": issue.issue_date,
        "alt_uniform_qty": qty,
        "alt_uniform_size": ", ".join(sizes) or None,
        "alt_uniform_kit": ", ".join(f"{int(q) if q == int(q) else q}x {n}" for n, q in kit.items()) or None,
        "alt_uniform_due_date": due,
    }


def update_employee(employee, months=None):
    if not employee or not frappe.db.exists("Employee", employee):
        return
    values = compute(employee, months)
    current = frappe.db.get_value("Employee", employee, list(STATUS_FIELDS), as_dict=True)
    if any(str(current.get(k) or "") != str(v or "") for k, v in values.items()):
        frappe.db.set_value("Employee", employee, values, update_modified=False)


def refresh_all():
    months = reissue_months()
    for name in frappe.get_all("Employee", pluck="name"):
        update_employee(name, months)


def uniform_issue_on_change(doc, method=None):
    """Employee Uniform Issue on_submit / on_cancel."""
    update_employee(doc.employee)


def settings_on_update(doc, method=None):
    """Uniform Issue Settings on_update: Reissue After (Months) may have changed."""
    before = doc.get_doc_before_save()
    if not before or cint(before.get("uniform_reissue_months")) != cint(doc.get("uniform_reissue_months")):
        refresh_all()


def mark_due_for_reissue():
    """Daily: Issued -> Due for Reissue once the Reissue Due Date comes."""
    for name in frappe.get_all("Employee", filters=[["alt_uniform_status", "=", ISSUED],
                                                     ["alt_uniform_due_date", "is", "set"],
                                                     ["alt_uniform_due_date", "<=", today()]], pluck="name"):
        update_employee(name)


@frappe.whitelist()
def employee_status_counts(filters=None):
    """Employee list cards: employees per status under the list's filters (without its status filter),
    counted with the user's permissions."""
    filters = frappe.parse_json(filters) if filters else []
    if isinstance(filters, dict):
        filters = [[k, "=", v] for k, v in filters.items()]
    # list filters come as [doctype, field, op, value] (or [field, op, value])
    filters = [f for f in (filters or []) if (f[1] if len(f) == 4 else f[0]) != "status"]
    statuses = frappe.get_list("Employee", filters=filters, pluck="status", limit_page_length=0)
    counts = Counter(statuses)
    return {"total": len(statuses), **{s: counts.get(s, 0) for s in ("Active", "Suspended", "Inactive", "Left")}}
