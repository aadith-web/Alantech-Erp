# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Is this record saved by a person, or made in the background by another one?

Used for fields that are mandatory for people only (setup/contact_mandatory.py,
setup/enquiry_description.py): a Contact made for a new User or a Lead made from an email lacks them.
"""

import frappe


def saved_by_user(doctype):
	"""The request itself saves a `doctype`: the form and frappe.client send it as `doc`, REST by its path."""
	request = getattr(frappe.local, "request", None)
	path = (getattr(request, "path", None) or "").split("/")
	if len(path) > 2 and path[1] == "api" and doctype in path and path[path.index(doctype) - 1] in ("resource", "document"):
		return True
	doc = (frappe.local.form_dict or {}).get("doc")
	if isinstance(doc, str):
		try:
			doc = frappe.parse_json(doc)
		except ValueError:
			return False
	return isinstance(doc, dict) and doc.get("doctype") == doctype
