# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Leave Application for a previous date: only by HR Manager, for another employee.

Set in HR Settings > Leaves with HRMS's own fields, switched on once by execute():

  Restrict Backdated Leave Application                    on
  Role Allowed to Create Backdated Leave Application      HR Manager
  Allow the Role to Backdate Own Leave (added here)       off: for other employees only

HRMS checks From Date on every save, so an application made in time could not be approved any more once the
leave had begun (the approver does not have the role). Here it is checked when the application is made and when
its dates or employee are changed.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, formatdate, getdate

SETTINGS = "HR Settings"
RESTRICT = "restrict_backdated_leave_application"
ROLE = "role_allowed_to_create_backdated_leave_application"
OWN = "alt_backdated_own_leave"
FLAG = "alt_backdated_leave"
CHECKED = ("employee", "from_date", "to_date")


def execute():
	"""after_migrate"""
	if not frappe.get_meta(SETTINGS).has_field(ROLE):
		return
	create_custom_fields(
		{
			SETTINGS: [
				{
					"fieldname": OWN,
					"label": "Allow the Role to Backdate Own Leave",
					"fieldtype": "Check",
					"insert_after": ROLE,
					"depends_on": f"eval:doc.{RESTRICT} == 1",
					"description": "If not ticked, the role can create a leave application for a previous date for other employees only",
				}
			]
		}
	)
	if frappe.db.get_default(FLAG):
		return
	frappe.db.set_single_value(SETTINGS, RESTRICT, 1)
	if not frappe.db.get_single_value(SETTINGS, ROLE):
		frappe.db.set_single_value(SETTINGS, ROLE, "HR Manager")
	frappe.db.set_default(FLAG, "1")


def refusal(employee, from_date):
	"""Why the user may not apply for `employee` from `from_date`, or None."""
	if not from_date or getdate(from_date) >= getdate() or frappe.session.user == "Administrator":
		return None
	if not cint(frappe.db.get_single_value(SETTINGS, RESTRICT)):
		return None
	role = frappe.db.get_single_value(SETTINGS, ROLE)
	if not role or role not in frappe.get_roles():
		return _("Leave cannot be applied for a previous date ({0}). Please contact {1}.").format(
			formatdate(from_date), _(role or "HR Manager")
		)
	own = frappe.db.get_value("Employee", employee, "user_id") == frappe.session.user if employee else False
	if own and not cint(frappe.db.get_single_value(SETTINGS, OWN)):
		return _("You can apply for a previous date ({0}) for other employees only, not for yourself.").format(
			formatdate(from_date)
		)
	return None


@frappe.whitelist()
def check(employee: str | None = None, from_date: str | None = None) -> str | None:
	"""For the form, as soon as From Date is picked."""
	return refusal(employee, from_date)


class AlantechLeaveApplication:
	"""Added to HRMS's Leave Application (hooks.py extend_doctype_class)."""

	def validate_dates(self):
		if not self.from_date or getdate(self.from_date) >= getdate():
			return super().validate_dates()
		before = None if self.is_new() else self.get_doc_before_save()
		if not before or any(str(before.get(f) or "") != str(self.get(f) or "") for f in CHECKED):
			if message := refusal(self.employee, self.from_date):
				frappe.throw(message, title=_("Previous Date Not Allowed"))
		self.validate_other_dates()

	def validate_other_dates(self):
		"""HRMS's validate_dates after its backdated check."""
		from hrms.hr.doctype.leave_application.leave_application import is_lwp

		if self.to_date and getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("To date cannot be before from date"))
		if (
			self.half_day
			and self.half_day_date
			and not getdate(self.from_date) <= getdate(self.half_day_date) <= getdate(self.to_date)
		):
			frappe.throw(_("Half Day Date should be between From Date and To Date"))
		if not is_lwp(self.leave_type):
			self.validate_dates_across_allocation()
			self.validate_back_dated_application()
