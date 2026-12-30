"""Module-wise notifications: a bell notification reaches only the users of its module.

Map agreed with the user (roles that receive a module's notifications):
  HR and Payroll, Employee Self Service and the HR / payroll modules:
      HR Manager, HR User, Payroll Manager
  Sales and CRM (and Selling, CRM):              Sales Manager, Sales User
  Assets, Stock:                                  Stock Manager, Stock User
  Buying:                                         Purchase Manager, Purchase User
  Accounts:                                       Accounts Manager, Accounts User
  Setup, System, Users, Automation and the other system modules:
      System Manager (and the Administrator account)

A user outside the module still gets a notification about a record that is theirs: the record's
owner, a user or approver named on the record (a Link to User), the employee whose record it is (Link to
Employee with their user), or that employee's reporting manager (Reports To: they review the appraisal, goals
and development plan). Notifications of modules not listed are sent as before.

Also: the same notification (same user, record and subject) is not created twice within
DUPLICATE_WINDOW_MINUTES (the same event can be queued twice, e.g. a save and a submit).

Hooked as override_doctype_class["Notification Log"] (hooks.py).
"""

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import NotificationLog
from frappe.utils import add_to_date, now_datetime

DUPLICATE_WINDOW_MINUTES = 10

HR_ROLES = {"HR Manager", "HR User", "Payroll Manager"}
SALES_ROLES = {"Sales Manager", "Sales User"}
STOCK_ROLES = {"Stock Manager", "Stock User"}
BUYING_ROLES = {"Purchase Manager", "Purchase User"}
ACCOUNTS_ROLES = {"Accounts Manager", "Accounts User"}
SYSTEM_ROLES = {"System Manager"}

MODULE_ROLES = {
	**dict.fromkeys(
		["HR and Payroll", "Employee Self Service", "HR", "Payroll", "India Payroll", "Tax and Benefits",
		 "Performance", "Expenses", "Leaves", "Shift and Attendance", "Recruitment", "Tenure", "HR Setup"],
		HR_ROLES,
	),
	**dict.fromkeys(["Sales and CRM", "CRM", "Selling"], SALES_ROLES),
	**dict.fromkeys(["Assets", "Stock"], STOCK_ROLES),
	"Buying": BUYING_ROLES,
	"Accounts": ACCOUNTS_ROLES,
	**dict.fromkeys(
		["Setup", "System", "Users", "Automation", "Desk", "Core", "Custom", "Workflow", "Email",
		 "Integrations", "Data", "Studio", "Printing", "Geo", "Website"],
		SYSTEM_ROLES,
	),
}


def allowed_roles(document_type):
	"""Roles that receive notifications about this DocType, None when the module is not mapped.
	Employee and any record linked to an employee are HR records, whatever module they sit in
	(Employee is in Setup on this site, which is otherwise for system roles)."""
	if not document_type or not frappe.db.exists("DocType", document_type):
		return None
	if document_type == "Employee" or _links_to_employee(document_type):
		return HR_ROLES
	module = frappe.db.get_value("DocType", document_type, "module")
	return MODULE_ROLES.get(module)


def _links_to_employee(document_type):
	return any(df.fieldtype == "Link" and df.options == "Employee" for df in frappe.get_meta(document_type).fields)


def _is_own_record(user, document_type, document_name):
	"""True when the record is the user's: owner, a User link on it, the employee's own record, or the
	record of an employee who reports to them."""
	if not document_type or not document_name or not frappe.db.exists(document_type, document_name):
		return False
	if frappe.db.get_value(document_type, document_name, "owner") == user:
		return True
	meta = frappe.get_meta(document_type)
	doc = frappe.get_doc(document_type, document_name)
	for df in meta.get("fields", []):
		value = doc.get(df.fieldname)
		if not value or df.fieldtype != "Link":
			continue
		if df.options == "User" and value == user:
			return True
		if df.options == "Employee":
			own, reports_to = frappe.db.get_value("Employee", value, ["user_id", "reports_to"]) or (None, None)
			if own == user or (reports_to and frappe.db.get_value("Employee", reports_to, "user_id") == user):
				return True
	return False


def notification_allowed(user, document_type, document_name):
	if user == "Administrator":
		return True
	roles = allowed_roles(document_type)
	if roles is None:
		return True
	user_roles = set(frappe.get_roles(user))
	# Admin is told about leave requests too, though Leave Application is an HR record
	if document_type == "Leave Application":
		roles = roles | SYSTEM_ROLES
	if user_roles & roles:
		return True
	# minimum quantity requests are for the purchase team, though Material Request is a Stock record
	if user_roles & BUYING_ROLES and _is_reorder_request(document_type, document_name):
		return True
	return _is_own_record(user, document_type, document_name)


def _is_reorder_request(document_type, document_name):
	return document_type == "Material Request" and bool(
		document_name and frappe.db.get_value(document_type, document_name, "auto_created_via_reorder")
	)

# Frappe's notice to the owner of an email that failed to send (email_queue.py). Not shown in the bell:
# the email itself is retried and the failure is in the Email Queue list.
FAILED_EMAIL_SUBJECT = "Failed to send email with subject"


class AlantechNotificationLog(NotificationLog):
	def insert(self, *args, **kwargs):
		if not notification_allowed(self.for_user, self.document_type, self.document_name):
			return self  # not for this user's module: nothing is created
		if (self.subject or "").startswith(FAILED_EMAIL_SUBJECT) or (self.subject or "").startswith(
			_("Failed to send email with subject")
		):
			return self  # failed-email notices are not created
		if self._is_recent_duplicate():
			return self
		return super().insert(*args, **kwargs)

	def _is_recent_duplicate(self):
		if not (self.for_user and self.subject):
			return False
		since = add_to_date(now_datetime(), minutes=-DUPLICATE_WINDOW_MINUTES)
		return bool(
			frappe.db.exists(
				"Notification Log",
				{
					"for_user": self.for_user,
					"subject": self.subject,
					"document_type": self.document_type,
					"document_name": self.document_name,
					"creation": [">=", since],
				},
			)
		)
