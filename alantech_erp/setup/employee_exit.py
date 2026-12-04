"""Employee status: not edited on the form, set by these rules only.

- New employee: always saved as Active.
- Employee list, row Actions menu: Suspend -> Suspended, Deactivate -> Inactive, Activate -> Active
  (set_employee_status, HR only).
- Exit: Relieving Date (Exit tab) today or earlier -> Left, on save (Employee.before_validate, so
  ERPNext's own Left checks still run: nobody Active may still report to them) and daily for a
  Relieving Date that was in the future when saved.

Saving an employee as anything but Active also disables the linked user (ERPNext
Employee.update_user_status); api/auth.py blocks login for Inactive and Left employees.
"""

import frappe
from frappe import _
from frappe.utils import formatdate, getdate, today

HR_ROLES = ("HR Manager", "HR User", "System Manager")
ACTIONS = {"suspend": "Suspended", "deactivate": "Inactive", "activate": "Active"}


def has_exited(doc) -> bool:
    return bool(
        doc.get("relieving_date")
        and getdate(doc.relieving_date) <= getdate(today())
        and doc.get("status") != "Left"
    )


def before_validate(doc, method=None):
    """Employee.before_validate: Active on create; Left once the Relieving Date has come."""
    if doc.is_new():
        doc.status = "Active"
    if has_exited(doc):
        doc.status = "Left"
        frappe.msgprint(
            _("Status set to Left: Relieving Date {0}.").format(formatdate(doc.relieving_date)),
            indicator="orange",
            alert=True,
        )


@frappe.whitelist()
def set_employee_status(employee: str, action: str) -> str:
    """Employee list row action: suspend / deactivate / activate an employee."""
    status = ACTIONS.get(action)
    if not status:
        frappe.throw(_("Unknown action {0}.").format(action))
    if not set(HR_ROLES) & set(frappe.get_roles()):
        frappe.throw(_("Only the HR department can change an employee's status."), frappe.PermissionError)

    doc = frappe.get_doc("Employee", employee)
    doc.check_permission("write")
    if doc.status == "Left":
        frappe.throw(_("{0} has left the company; their status cannot be changed.").format(doc.employee_name))
    if doc.status == status:
        return status
    doc.status = status
    doc.flags.ignore_mandatory = True
    doc.save()
    return doc.status


def mark_exited_employees():
    """Daily: employees whose Relieving Date has come and who are not Left yet -> Left."""
    names = frappe.get_all(
        "Employee",
        # "is set" too: Frappe's "<=" on a date also matches an empty date
        filters=[
            ["status", "!=", "Left"],
            ["relieving_date", "is", "set"],
            ["relieving_date", "<=", today()],
        ],
        pluck="name",
    )
    for name in names:
        try:
            doc = frappe.get_doc("Employee", name)
            doc.flags.ignore_mandatory = True
            doc.save(ignore_permissions=True)  # before_validate sets Left
            frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            frappe.log_error(title=f"Exit: could not set Employee {name} Left")
