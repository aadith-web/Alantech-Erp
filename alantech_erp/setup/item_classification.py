# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Item code and name for raw material items, as on the item builder site.

Only Items in the Raw Material item group (and its child groups) use this flow. Other item groups
are untouched: the override below hands them straight to ERPNext.

Flow for a new standard raw material item:
  1. pick Category > Sub Category > Micro Category, e.g. Chemicals > Acid > Hydro Chloric Acid
  2. the item code shows live: prefix CHACHC + the next free 11-digit serial (CHACHC00000000003)
  3. if the Micro Category has a Live Item Classification, its attributes are listed (one input each);
     the item name is built from the Category's Item Name Rule, e.g. {Micro Category} {Concentration / Spec}
  4. on save the code is fixed; an item with the same Micro Category and attribute values is refused

A vendor specific item keeps the code and name typed by the user.
"""

import re

import frappe
from erpnext.stock.doctype.item.item import Item
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils.nestedset import get_descendants_of

from alantech_erp.alantech.doctype.item_classification.item_classification import get_classification_setup

RAW_MATERIAL_GROUP = "Raw Material"
STANDARD_ITEM = "Standard item"
VENDOR_ITEM = "Vendor specific item"
SERIAL_DIGITS = 11
# Tokens of an Item Name Rule: {Micro Category}, {Concentration / Spec}. Angle brackets also work,
# but Frappe strips <...> from text fields when saving, so braces are the form to type.
TOKEN = re.compile(r"[{<]([^{}<>]+)[}>]")
HSN_PATTERN = re.compile(r"^\d{6,8}$")


# --- pure helpers (no database) -------------------------------------------------------------

def render_item_name(rule, labels):
	"""Fill the tokens of an Item Name Rule. Unknown or empty tokens become nothing."""
	if not rule:
		return ""
	text = TOKEN.sub(lambda match: str(labels.get(match.group(1).strip()) or ""), rule)
	return re.sub(r"\s+", " ", text).strip()


def format_item_code(prefix, serial):
	return f"{prefix}{int(serial):0{SERIAL_DIGITS}d}"


def next_serial(existing_codes, prefix):
	"""Next free serial for a prefix, from the item codes already in use."""
	highest = 0
	for code in existing_codes:
		if not code or not code.startswith(prefix):
			continue
		tail = code[len(prefix):]
		if len(tail) == SERIAL_DIGITS and tail.isdigit():
			highest = max(highest, int(tail))
	return highest + 1


def missing_mandatory(setup_attributes, entries):
	"""Mandatory attributes that have no value in the entries (setup rows: attribute, is_mandatory)."""
	filled = {entry.attribute: (entry.value or "").strip() for entry in entries}
	return [row.attribute for row in setup_attributes if row.is_mandatory and not filled.get(row.attribute)]


def invalid_values(allowed, entries):
	"""Entries whose value is not in the allowed list. allowed: {attribute: set of lower-case values}."""
	bad = []
	for entry in entries:
		value = (entry.value or "").strip()
		values = allowed.get(entry.attribute)
		if value and values and value.lower() not in values:
			bad.append((entry.attribute, value))
	return bad


def value_signature(pairs):
	"""A comparable key for (attribute, value) pairs, ignoring case and blank values."""
	return frozenset((attribute, (value or "").strip().lower()) for attribute, value in pairs if (value or "").strip())


# --- database helpers ------------------------------------------------------------------------

def is_raw_material_group(item_group):
	if not item_group:
		return False
	if item_group == RAW_MATERIAL_GROUP:
		return True
	return item_group in get_descendants_of("Item Group", RAW_MATERIAL_GROUP, ignore_permissions=True)


def category_path(micro_category):
	"""Category, Sub Category and Micro Category of a Micro Category, with the item code prefix (CH + AC + HC)."""
	micro = None
	if micro_category:
		micro = frappe.db.get_value(
			"Item Category Master",
			micro_category,
			["level", "code", "category_name", "parent_item_category"],
			as_dict=True,
		)
	if not micro or micro.level != "Micro Category":
		frappe.throw(_("Pick a Micro Category for this raw material item."))

	sub = frappe.db.get_value(
		"Item Category Master", micro.parent_item_category, ["code", "category_name", "parent_item_category"], as_dict=True
	)
	top = frappe.db.get_value(
		"Item Category Master", sub.parent_item_category, ["code", "category_name", "naming_rule"], as_dict=True
	)
	return frappe._dict(
		prefix=f"{top.code}{sub.code}{micro.code}",
		category=sub.parent_item_category,
		category_name=top.category_name,
		sub_category=micro.parent_item_category,
		sub_category_name=sub.category_name,
		micro_category=micro_category,
		micro_category_name=micro.category_name,
		naming_rule=top.naming_rule,
	)


def classification_for(micro_category):
	return frappe.db.get_value("Item Classification", {"micro_category": micro_category}, "name")


def live_classification(micro_category):
	"""The classification that sets the attributes of items: only a Live one counts."""
	return frappe.db.get_value(
		"Item Classification", {"micro_category": micro_category, "status": "Live"}, "name"
	)


def next_item_code(prefix):
	codes = frappe.get_all("Item", filters={"item_code": ["like", f"{prefix}%"]}, pluck="item_code")
	return format_item_code(prefix, next_serial(codes, prefix))


@frappe.whitelist()
def get_micro_setup(micro_category):
	"""Used by the Item form when a Micro Category is picked: prefix, live item code and attributes."""
	path = category_path(micro_category)
	draft = classification_for(micro_category)
	live = live_classification(micro_category)
	setup = get_classification_setup(live) if live else {"attributes": []}
	if live:
		status = "Live"
	elif draft:
		status = "Draft"
	else:
		status = "Not configured"
	return {
		"prefix": path.prefix,
		"item_code": next_item_code(path.prefix),
		"status": status,
		"classification": live,
		# a Draft classification is shown as a notice; its attributes are not used until it is published
		"draft_classification": draft if draft and not live else None,
		"attributes": setup["attributes"],
	}


@frappe.whitelist()
def get_item_preview(micro_category, attributes=None):
	"""The item code and the item name the item will get on save, from the Micro Category and the
	attribute values picked so far (the item name is empty when the Category has no Item Name Rule)."""
	if isinstance(attributes, str):
		attributes = frappe.parse_json(attributes) or []
	path = category_path(micro_category)
	labels = {
		"Category": path.category_name,
		"Sub Category": path.sub_category_name,
		"Micro Category": path.micro_category_name,
	}
	for row in attributes or []:
		labels[row.get("attribute")] = (row.get("value") or "").strip()
	return {
		"item_code": next_item_code(path.prefix),
		"item_name": render_item_name(path.naming_rule, labels),
	}


@frappe.whitelist()
def check_raw_material_group(item_group):
	return is_raw_material_group(item_group)


# --- the Item override -----------------------------------------------------------------------

class AlantechItem(Item):
	def autoname(self):
		if self.is_new() and self.is_standard_raw_material():
			path = category_path(self.get("alt_micro_category"))
			self.alt_item_classification_code = path.prefix
			self.item_code = next_item_code(path.prefix)
		super().autoname()

	def validate(self):
		if self.uses_flow():
			self.set_category_path()
			self.validate_micro_not_changed()
			self.validate_attributes()
			self.set_name_from_rule()
			self.validate_no_duplicate()
			self.validate_hsn()
		super().validate()

	def is_standard_raw_material(self):
		return (self.get("alt_item_type") or STANDARD_ITEM) == STANDARD_ITEM and is_raw_material_group(self.item_group)

	def uses_flow(self):
		"""Standard raw material: the Micro Category drives the code. Items saved before this flow keep
		working until someone picks a Micro Category on them."""
		if not self.is_standard_raw_material():
			return False
		return self.is_new() or bool(self.get("alt_micro_category"))

	def set_category_path(self):
		path = category_path(self.get("alt_micro_category"))
		self.alt_category = path.category
		self.alt_sub_category = path.sub_category
		self.alt_item_classification_code = path.prefix

	def validate_micro_not_changed(self):
		if self.is_new():
			return
		previous = frappe.db.get_value("Item", self.name, "alt_micro_category")
		if previous and previous != self.alt_micro_category:
			frappe.throw(_("The Micro Category of an item cannot be changed after it is created. Create a new item instead."))

	def validate_attributes(self):
		classification = live_classification(self.alt_micro_category)
		if not classification:
			self.set("alt_attribute_values", [])
			return

		setup = get_classification_setup_rows(classification)
		allowed = _allowed_values(classification)
		shown = _allowed_display(classification)

		entries = self.get("alt_attribute_values") or []
		known = {row.attribute for row in setup}
		unknown = [entry.attribute for entry in entries if entry.attribute not in known]
		if unknown:
			frappe.throw(_("{0} is not an attribute of this Micro Category.").format(", ".join(unknown)))

		values_by_attribute = {entry.attribute: entry for entry in entries}
		self.set("alt_attribute_values", [])
		for row in setup:
			entry = values_by_attribute.get(row.attribute)
			self.append("alt_attribute_values", {
				"attribute": row.attribute,
				"is_mandatory": row.is_mandatory,
				"allowed_values": ", ".join(shown.get(row.attribute, [])),
				"value": (entry.value or "").strip() if entry else "",
			})
		entries = self.get("alt_attribute_values")

		missing = missing_mandatory(setup, entries)
		if missing:
			frappe.throw(_("Enter the mandatory attributes: {0}.").format(", ".join(missing)))

		bad = invalid_values(allowed, entries)
		if bad:
			attribute, value = bad[0]
			frappe.throw(_("{0} is not an allowed value for {1}.").format(value, attribute))

	def set_name_from_rule(self):
		path = category_path(self.alt_micro_category)
		labels = {
			"Category": path.category_name,
			"Sub Category": path.sub_category_name,
			"Micro Category": path.micro_category_name,
		}
		for entry in self.get("alt_attribute_values") or []:
			labels[entry.attribute] = (entry.value or "").strip()
		name = render_item_name(path.naming_rule, labels)
		if name:
			self.item_name = name
		elif not (self.item_name or "").strip() or self.item_name == self.item_code:
			frappe.throw(_("Enter the Item Name, or set an Item Name Rule on the Category."))

	def validate_no_duplicate(self):
		entries = self.get("alt_attribute_values") or []
		mine = value_signature((entry.attribute, entry.value) for entry in entries)
		if not mine:
			return
		filters = {"alt_micro_category": self.alt_micro_category}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		others = frappe.get_all("Item", filters=filters, pluck="name")
		if not others:
			return
		rows = frappe.get_all(
			"Item Attribute Entry",
			filters={"parenttype": "Item", "parentfield": "alt_attribute_values", "parent": ["in", others]},
			fields=["parent", "attribute", "value"],
		)
		by_item = {}
		for row in rows:
			by_item.setdefault(row.parent, []).append((row.attribute, row.value))
		for item_name, pairs in by_item.items():
			if value_signature(pairs) == mine:
				frappe.throw(_("Item {0} already has the same Micro Category and values.").format(item_name))

	def validate_hsn(self):
		if not self.meta.has_field("gst_hsn_code"):
			return
		hsn = (self.get("gst_hsn_code") or "").strip()
		if not HSN_PATTERN.match(hsn):
			frappe.throw(_("Enter the HSN/SAC code: 6 to 8 digits."))


def _allowed_values(classification):
	"""Active values of the Dropdown list attributes: {attribute: set of lower-case values}.
	Text attributes are not in the map, so any value is accepted for them."""
	allowed = {}
	doc = frappe.get_cached_doc("Item Classification", classification)
	dropdown = {row.attribute for row in doc.attributes if (row.attribute_type or "Dropdown list") == "Dropdown list"}
	for row in doc.attribute_values:
		if row.is_active and row.attribute in dropdown:
			allowed.setdefault(row.attribute, set()).add((row.value or "").strip().lower())
	return allowed


def _allowed_display(classification):
	"""Active values in the case they were typed, for display on the item form."""
	shown = {}
	for row in frappe.get_cached_doc("Item Classification", classification).attribute_values:
		if row.is_active:
			shown.setdefault(row.attribute, []).append((row.value or "").strip())
	return shown


def get_classification_setup_rows(classification):
	"""Attribute rows of a classification in order: attribute, type and is_mandatory."""
	doc = frappe.get_cached_doc("Item Classification", classification)
	rows = sorted(doc.attributes, key=lambda r: (r.sort_order or 0, r.idx or 0))
	return [
		frappe._dict(
			attribute=row.attribute,
			attribute_type=row.attribute_type or "Dropdown list",
			is_mandatory=1 if row.is_mandatory else 0,
		)
		for row in rows
	]


# --- custom fields on Item -------------------------------------------------------------------

ITEM_FIELDS = [
	{
		"fieldname": "alt_item_type",
		"label": "Item Type",
		"fieldtype": "Select",
		"options": f"{STANDARD_ITEM}\n{VENDOR_ITEM}",
		"default": STANDARD_ITEM,
		"insert_after": "item_group",
		"description": "Raw material items only. A standard item gets its code from the Micro Category.",
	},
	{
		"fieldname": "alt_category",
		"label": "Category",
		"fieldtype": "Link",
		"options": "Item Category Master",
		"insert_after": "alt_item_type",
	},
	{
		"fieldname": "alt_sub_category",
		"label": "Sub Category",
		"fieldtype": "Link",
		"options": "Item Category Master",
		"insert_after": "alt_category",
	},
	{
		"fieldname": "alt_micro_category",
		"label": "Micro Category",
		"fieldtype": "Link",
		"options": "Item Category Master",
		"insert_after": "alt_sub_category",
	},
	{
		"fieldname": "alt_item_classification_code",
		"label": "Item Code Prefix",
		"fieldtype": "Data",
		"read_only": 1,
		"insert_after": "alt_micro_category",
	},
	{
		"fieldname": "alt_attribute_values",
		"label": "Attributes",
		"fieldtype": "Table",
		"options": "Item Attribute Entry",
		"insert_after": "alt_item_classification_code",
	},
	{
		"fieldname": "alt_alias_name",
		"label": "Alias Name",
		"fieldtype": "Data",
		"insert_after": "alt_attribute_values",
		"description": "Another name people search for.",
	},
]


def ensure_item_fields():
	"""after_migrate: keep the item code fields on Item."""
	create_custom_fields({"Item": ITEM_FIELDS}, update=True)
