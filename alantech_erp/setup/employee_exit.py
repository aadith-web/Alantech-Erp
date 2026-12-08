"""Employee status: not edited on the form, set by these rules only.

- New employee: always saved as Active.
- Employee list, row Actions menu: Suspend -> Suspended, Deactivate -> Inactive, Activate -> Active
  (set_employee_status, HR only).
- Exit: Relieving Date (Exit tab) today or earlier -> Left, on save (Employee.before_validate, so
  ERPNext's own Left checks still run: nobody Active may still report to them) and hourly for a
  Relieving Date that was in the future when saved. Leaving does not ask for the profile fields
  still missing (employee_validation.validate_required_on_create skips a Left employee).

Saving an employee as anything but Active also disables the linked user (ERPNext
Employee.update_user_status); api/auth.py words the login message for Inactive and Left employees.

Relieved employee keeps no access (ClickUp 14yr2e595dg,
https://app.clickup.com/t/1300450000005275/14yr2e595dg):
- login (hooks on_login -> block_exited_login): refused once the Relieving Date has come, even
  while the status is still Active, and for Left / Inactive / Suspended employees;
- hourly job (mark_exited_employees): when the employee cannot be set Left (ERPNext: Active
  employees still report to them), their user is disabled anyway, which also ends their open
  sessions, and the HR Managers get one notification to reassign the reportees.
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
    """Hourly: employees whose Relieving Date has come and who are not Left yet -> Left.
    When that is refused, their login goes anyway (disable_user) and HR is told why (notify_hr)."""
    rows = frappe.get_all(
        "Employee",
        # "is set" too: Frappe's "<=" on a date also matches an empty date
        filters=[
            ["status", "!=", "Left"],
            ["relieving_date", "is", "set"],
            ["relieving_date", "<=", today()],
        ],
        fields=["name", "employee_name", "user_id"],
    )
    from erpnext.setup.doctype.employee.employee import InactiveEmployeeStatusError

    for row in rows:
        reason = None
        # a failed save undoes only this employee's changes
        frappe.db.savepoint("alt_exit")
        try:
            doc = frappe.get_doc("Employee", row.name)
            doc.flags.ignore_mandatory = True
            doc.save(ignore_permissions=True)  # before_validate sets Left
            frappe.db.commit()
        except InactiveEmployeeStatusError:
            frappe.db.rollback(save_point="alt_exit")
            reason = "reportees"
        except Exception:
            frappe.db.rollback(save_point="alt_exit")
            reason = "error"
            frappe.log_error(title=f"Exit: could not set Employee {row.name} Left")
        if reason:
            disable_user(row.user_id)
            notify_hr(row, reason)
            frappe.db.commit()


def disable_user(user_id):
    """Disable a relieved employee's user; Frappe ends their open sessions with it."""
    if not user_id or user_id in ("Administrator", "Guest") or not frappe.db.exists("User", user_id):
        return
    user = frappe.get_doc("User", user_id)
    if not user.enabled:
        return
    user.enabled = 0
    user.save(ignore_permissions=True)


def notify_hr(row, reason):
    """One bell notification per HR Manager and employee: the employee could not be set Left."""
    if reason == "reportees":
        subject = _("{0} could not be set to Left: employees still report to them. Reassign their reportees; "
                    "their login is already disabled.").format(row.employee_name or row.name)
    else:
        subject = _("{0} could not be set to Left on their Relieving Date (see Error Log); "
                    "their login is already disabled.").format(row.employee_name or row.name)
    for user in hr_managers():
        if frappe.db.exists("Notification Log", {"for_user": user, "document_type": "Employee",
                                                  "document_name": row.name, "subject": subject}):
            continue
        frappe.get_doc({
            "doctype": "Notification Log",
            "for_user": user,
            "type": "Alert",
            "document_type": "Employee",
            "document_name": row.name,
            "subject": subject,
        }).insert(ignore_permissions=True)


def hr_managers():
    users = frappe.get_all("Has Role", filters={"role": "HR Manager", "parenttype": "User"}, pluck="parent")
    return frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1,
                                           "user_type": "System User", "name": ["not in", ("Administrator", "Guest")]},
                          pluck="name")


BLOCKED_STATUSES = ("Inactive", "Left", "Suspended")


def login_block_reason(user):
    """The employee status that keeps `user` out ("Suspended", "Left", ...), or None.
    A Relieving Date that has come counts as Left, even before the status is set."""
    if not user or user in ("Administrator", "Guest"):
        return None
    rows = frappe.get_all("Employee", filters={"user_id": user}, fields=["status", "relieving_date"])
    for row in rows:
        if row.status in BLOCKED_STATUSES:
            return row.status
        if row.relieving_date and getdate(row.relieving_date) <= getdate(today()):
            return "Left"
    return None


def block_exited_login(login_manager):
    """hooks on_login: a relieved / Left / Inactive / Suspended employee cannot sign in."""
    status = login_block_reason(login_manager.user)
    if not status:
        return
    if status == "Suspended":
        message = _("Your account is suspended. Please contact Administrator.")
    else:
        message = _("Your account is inactive. Please contact Administrator.")
    frappe.throw(message, frappe.AuthenticationError, title=_("Login Blocked"))
