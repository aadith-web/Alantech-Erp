# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class LeaveApplicationRead(Document):
	pass


def on_doctype_update():
	frappe.db.add_unique("Leave Application Read", ["leave_application", "user"], "unique_application_user")
