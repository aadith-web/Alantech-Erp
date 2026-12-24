# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Who changed which value of a record, and when.

Frappe writes a Version for every save of a document whose DocType has Track Changes. This adds:
  Track Changes   on for the documents that came without it (TRACKED), after_migrate. Switched off on a
                  site by hand (Customize Form) it stays off.
  System changes  a status the system sets goes straight to the database, which leaves no Version: a Lead
                  becomes Converted when its Customer is made, a Deal moves with its Quotation. StatusTrail
                  (Lead, Opportunity, Quotation: db_set) and set_value() write the Version for these, in the
                  name of the user whose action caused it, with the document it came from when known.
  Recent Changes  the form's side panel and its "View all" popup (public/js/change_log.js, get_changes).
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, strip_html

TRACKED = (
	"Lead", "Opportunity", "Quotation", "Contact", "Address", "Material Request", "Request for Quotation",
	"Supplier Quotation", "Project", "Task", "Leave Application", "Expense Claim", "Employee Advance",
	"Approval Delegation", "Warranty Claim", "Issue", "Contract",
)
# written by the system, worth a line in the log
TRAIL_FIELDS = ("status", "sales_stage", "workflow_state")
MAX_TEXT = 140


def execute():
	"""after_migrate"""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype in TRACKED:
		if not frappe.db.exists("DocType", doctype) or frappe.get_meta(doctype).track_changes:
			continue
		if frappe.db.exists("Property Setter", {"doc_type": doctype, "property": "track_changes"}):
			continue  # switched off on this site
		make_property_setter(doctype, None, "track_changes", 1, "Check", for_doctype=True)


# --------------------------------------------------------------------------- changes made by the system
def log(doctype, name, changes, via=None):
	"""A Version for {field: (old, new)}. via: (doctype, name) of the document that caused it."""
	changed = [[f, old, new] for f, (old, new) in changes.items() if cstr(old) != cstr(new)]
	if not changed or not frappe.get_meta(doctype).track_changes:
		return
	if frappe.flags.in_import or frappe.flags.in_migrate or frappe.flags.in_patch or frappe.flags.in_install:
		return
	via = via or frappe.flags.alt_change_via
	data = {"changed": changed, "added": [], "removed": [], "row_changed": []}
	if via:
		data["updater_reference"] = {
			"doctype": via[0], "docname": via[1], "label": _("via {0} {1}").format(_(via[0]), via[1])
		}
	frappe.get_doc(
		{"doctype": "Version", "ref_doctype": doctype, "docname": cstr(name), "data": frappe.as_json(data, indent=None)}
	).insert(ignore_permissions=True)


def set_value(doctype, name, values, via=None, **kwargs):
	"""frappe.db.set_value, with a Version for the status fields among the values."""
	fields = [f for f in TRAIL_FIELDS if f in values and frappe.get_meta(doctype).has_field(f)]
	old = frappe.db.get_value(doctype, name, fields, as_dict=True) if fields else None
	frappe.db.set_value(doctype, name, values, **kwargs)
	if old:
		log(doctype, name, {f: (old[f], values[f]) for f in fields}, via)


class StatusTrail:
	"""Added to Lead, Opportunity and Quotation: db_set of a status field leaves a Version."""

	def db_set(self, fieldname, value=None, *args, **kwargs):
		values = fieldname if isinstance(fieldname, dict) else {fieldname: value}
		fields = [f for f in TRAIL_FIELDS if f in values and self.meta.has_field(f)]
		# from the database: the document often has the new value already
		old = frappe.db.get_value(self.doctype, self.name, fields, as_dict=True) if fields and not self.is_new() else None
		super().db_set(fieldname, value, *args, **kwargs)
		if old:
			log(self.doctype, self.name, {f: (old[f], values[f]) for f in fields})


class CustomerTrail:
	"""Added to Customer: the Lead it was made from says which Customer converted it."""

	def update_lead_status(self):
		before = frappe.flags.alt_change_via
		frappe.flags.alt_change_via = (self.doctype, self.name)
		try:
			super().update_lead_status()
		finally:
			frappe.flags.alt_change_via = before


# --------------------------------------------------------------------------- Recent Changes
def _text(value, df, doc):
	if value in (None, ""):
		return ""
	if df and df.fieldtype == "Check":
		return _("Yes") if cint(value) else _("No")
	if df and df.fieldtype in ("Date", "Datetime", "Currency", "Float", "Percent", "Time", "Duration"):
		value = frappe.format_value(value, df, doc)
	elif df and df.fieldtype == "Select":
		value = _(cstr(value))
	text = " ".join(strip_html(cstr(value)).split())
	return text[:MAX_TEXT] + "…" if len(text) > MAX_TEXT else text


def _field_label(meta, fieldname, levels):
	"""Label of a field the user may see on the form, else None."""
	if fieldname == "workflow_state":
		return _("Approval Status")
	df = meta.get_field(fieldname)
	if not df or df.hidden or not df.label or cint(df.permlevel) not in levels or df.fieldtype == "Password":
		return None
	return _(df.label, context=meta.name)


def _version_lines(version, doc, levels):
	data = frappe.parse_json(version.data) or {}
	meta = doc.meta
	lines = []
	for fieldname, old, new in data.get("changed") or []:
		if fieldname == "docstatus":
			lines.append({"text": {1: _("Submitted"), 2: _("Cancelled")}.get(cint(new), _("Draft"))})
			continue
		label = _field_label(meta, fieldname, levels)
		df = meta.get_field(fieldname)
		if df and df.fieldtype in frappe.model.numeric_fieldtypes and flt(old) == flt(new):
			continue  # empty became 0
		if label:
			lines.append({"label": label, "old": _text(old, df, doc), "new": _text(new, df, doc)})
	for key, text in (("added", _("{0} row(s) added")), ("removed", _("{0} row(s) removed"))):
		count = {}
		for row in data.get(key) or []:
			count[row[0]] = count.get(row[0], 0) + 1
		for table, n in count.items():
			if label := _field_label(meta, table, levels):
				lines.append({"label": label, "text": text.format(n)})
	for table, idx, _name, changes in [r[:4] for r in data.get("row_changed") or []]:
		table_label = _field_label(meta, table, levels)
		if not table_label:
			continue
		child = frappe.get_meta(meta.get_field(table).options)
		for fieldname, old, new in changes:
			if label := _field_label(child, fieldname, levels):
				df = child.get_field(fieldname)
				lines.append({
					"label": _("{0}, row {1}: {2}").format(table_label, cint(idx) + 1, label),
					"old": _text(old, df, doc), "new": _text(new, df, doc),
				})
	via = (data.get("updater_reference") or {}).get("label")
	return lines, via


@frappe.whitelist()
def get_changes(doctype: str, name: str, start: int = 0, limit: int = 20):
	"""{"changes": [{by, when, lines, via}], "next": start of the next page or None}, newest first."""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	levels = set(doc.get_permlevel_access("read")) | {0}
	start, limit = cint(start), min(cint(limit) or 20, 100)
	out, names = [], {}

	def person(user):
		if user not in names:
			names[user] = frappe.utils.get_fullname(user)
		return names[user]

	# some versions hold hidden fields only: read on until the page is full
	while len(out) < limit:
		versions = frappe.get_all(
			"Version",
			filters={"ref_doctype": doctype, "docname": cstr(name)},
			fields=["owner", "creation", "data"],
			order_by="creation desc, name desc",
			start=start,
			page_length=limit,
		)
		for version in versions:
			start += 1
			lines, via = _version_lines(version, doc, levels)
			if lines:
				out.append({"by": person(version.owner), "when": version.creation, "lines": lines, "via": via})
				if len(out) == limit:
					break
		if len(versions) < limit:
			break
	more = frappe.db.count("Version", {"ref_doctype": doctype, "docname": cstr(name)}) > start
	return {"changes": out, "next": start if more else None}
