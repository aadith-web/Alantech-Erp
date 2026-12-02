# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Disciplinary Letter Log: one issued letter (ClickUp 14yr2e58rwv).

Made only by disciplinary_case.generate_letter (Generate Letter on an Approved case); nobody
creates or edits one by hand (in_create, no write permission). Whoever can read the case can read
its letters and the PDF (has_permission / get_permission_query_conditions follow the case, so the
employee sees them once the case is closed). Hooks: hooks.py permission_query_conditions,
has_permission.
"""

import frappe
from frappe.model.document import Document

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc


class DisciplinaryLetterLog(Document):
	pass


def get_permission_query_conditions(user=None):
	cases = dc.get_permission_query_conditions(user)
	if not cases:
		return ""
	return f"`tabDisciplinary Letter Log`.`case` in (select `name` from `tab{dc.DOCTYPE}` where {cases})"


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if dc.is_admin(user):
		return True
	if ptype not in (None, "read", "print", "email", "report", "export"):
		return False  # an issued letter is a record: not changed
	if not doc.get("case"):
		return False
	return frappe.has_permission(dc.DOCTYPE, "read", doc=doc.case, user=user)
