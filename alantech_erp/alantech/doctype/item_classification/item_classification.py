# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Item Classification: the setup behind a raw material's attributes, name and item values.

One classification per Micro Category. Its attributes come from the Category above it (set once there);
for each Dropdown list attribute it lists the values, each Active or not. A classification is a Draft
while it is being set up. Publishing it makes it Live; only a Live classification sets the attributes
of items.
"""

import frappe
from frappe import _
from frappe.model.document import Document

DROPDOWN = "Dropdown list"
TEXT = "Text"


class ItemClassification(Document):
	def autoname(self):
		# the name is the item code prefix (CH + AC + HC), known from the Micro Category
		self.set_path_and_code()
		self.name = self.classification_code

	def validate(self):
		if not self.status:
			self.status = "Draft"
		self.set_path_and_code()
		self.sync_attributes_from_category()
		self.copy_values_if_new()
		self.validate_values()
		self.validate_no_other_classification()

	def sync_attributes_from_category(self):
		"""The attributes come from the Category: every classification under it uses all of them."""
		category = frappe.get_doc("Item Category Master", self.category)
		rows = sorted(category.category_attributes or [], key=lambda r: (r.sort_order or 0, r.idx or 0))
		wanted = {row.attribute for row in rows}
		orphans = sorted({row.attribute for row in self.attribute_values or []} - wanted)
		if orphans:
			frappe.throw(
				_("Values exist for {0}, which is no longer an attribute of {1}. Remove those values first.").format(
					", ".join(orphans), category.category_name
				)
			)
		self.set("attributes", [])
		for row in rows:
			self.append("attributes", {
				"attribute": row.attribute,
				"attribute_type": row.attribute_type or DROPDOWN,
				"is_mandatory": row.is_mandatory,
				"sort_order": row.sort_order,
			})

	def copy_values_if_new(self):
		"""Start From a Live classification of the same Category: copy its Dropdown list values."""
		if not self.is_new() or self.start_from != "Copy from a classification" or self.attribute_values:
			return
		if not self.copy_from:
			frappe.throw(_("Pick the classification to copy from."))
		source = frappe.get_doc("Item Classification", self.copy_from)
		if source.status != "Live":
			frappe.throw(_("{0} is not Live. Copy from a Live classification.").format(source.name))
		if source.category != self.category:
			frappe.throw(_("Copy from a classification in the same Category."))
		dropdown = {row.attribute for row in self.attributes if row.attribute_type == DROPDOWN}
		for value in source.attribute_values:
			if value.attribute in dropdown:
				self.append("attribute_values", {
					"attribute": value.attribute,
					"value": value.value,
					"is_active": value.is_active,
				})

	def set_path_and_code(self):
		micro = frappe.db.get_value("Item Category Master", self.micro_category, ["level", "code", "parent_item_category"], as_dict=True)
		if not micro or micro.level != "Micro Category":
			frappe.throw(_("Pick a Micro Category."))
		sub = frappe.db.get_value("Item Category Master", micro.parent_item_category, ["code", "parent_item_category"], as_dict=True)
		top = frappe.db.get_value("Item Category Master", sub.parent_item_category, ["code", "naming_rule"], as_dict=True)
		self.sub_category = micro.parent_item_category
		self.category = sub.parent_item_category
		self.naming_rule = top.naming_rule
		self.classification_code = f"{top.code}{sub.code}{micro.code}"

	def validate_values(self):
		types = {row.attribute: row.attribute_type for row in self.attributes or []}
		seen = set()
		for index, row in enumerate(self.attribute_values or [], start=1):
			if row.attribute not in types:
				frappe.throw(_("Row #{0}: {1} is not an attribute of this Category.").format(index, row.attribute))
			if types[row.attribute] != DROPDOWN:
				frappe.throw(_("Row #{0}: {1} is a Text attribute, so it has no values to list.").format(index, row.attribute))
			row.value = (row.value or "").strip()
			if not row.value:
				frappe.throw(_("Row #{0}: enter the value for {1}.").format(index, row.attribute))
			key = (row.attribute, row.value.lower())
			if key in seen:
				frappe.throw(_("Row #{0}: value {1} is listed twice for {2}.").format(index, row.value, row.attribute))
			seen.add(key)
			row.is_active = 0 if row.is_active is not None and not int(row.is_active) else 1

	def validate_no_other_classification(self):
		if frappe.db.exists("Item Classification", {"micro_category": self.micro_category, "name": ["!=", self.name]}):
			frappe.throw(_("{0} already has a classification.").format(self.micro_category))


@frappe.whitelist()
def get_category_attributes(micro_category):
	"""Attributes of the Category above a Micro Category, for the classification form (before it is saved)."""
	sub = frappe.db.get_value("Item Category Master", micro_category, "parent_item_category")
	category = frappe.db.get_value("Item Category Master", sub, "parent_item_category") if sub else None
	if not category:
		return {"category": None, "attributes": []}
	doc = frappe.get_doc("Item Category Master", category)
	rows = sorted(doc.category_attributes or [], key=lambda r: (r.sort_order or 0, r.idx or 0))
	return {
		"category": doc.name,
		"category_name": doc.category_name,
		"attributes": [
			{"attribute": r.attribute, "attribute_type": r.attribute_type or DROPDOWN, "is_mandatory": r.is_mandatory}
			for r in rows
		],
	}


@frappe.whitelist()
def add_category_attribute(micro_category, attribute, attribute_type=DROPDOWN, is_mandatory=0):
	"""Add an attribute to the Category above a Micro Category, from the classification form.
	The Category saves it (and creates the Item Attribute name if it is new)."""
	sub = frappe.db.get_value("Item Category Master", micro_category, "parent_item_category")
	category = frappe.db.get_value("Item Category Master", sub, "parent_item_category") if sub else None
	if not category:
		frappe.throw(_("Pick a Micro Category first."))
	doc = frappe.get_doc("Item Category Master", category)
	doc.check_permission("write")
	name = (attribute or "").strip()
	if not name:
		frappe.throw(_("Enter the attribute name."))
	if any((row.attribute or "").strip().lower() == name.lower() for row in doc.category_attributes or []):
		frappe.throw(_("{0} is already an attribute of {1}.").format(name, doc.category_name))
	doc.append("category_attributes", {
		"attribute": name,
		"attribute_type": attribute_type or DROPDOWN,
		"is_mandatory": 1 if str(is_mandatory) in ("1", "true", "True") else 0,
	})
	doc.save()
	return {"category": doc.name, "attributes": [row.attribute for row in doc.category_attributes]}


@frappe.whitelist()
def publish_classification(name):
	"""Make a Draft classification Live. Every Dropdown list attribute needs at least one Active value."""
	doc = frappe.get_doc("Item Classification", name)
	doc.check_permission("write")

	empty = []
	active = {}
	for row in doc.attribute_values:
		if row.is_active:
			active[row.attribute] = active.get(row.attribute, 0) + 1
	for row in doc.attributes:
		if row.attribute_type == DROPDOWN and not active.get(row.attribute):
			empty.append(row.attribute)
	if empty:
		frappe.throw(_("Add at least one Active value for: {0}.").format(", ".join(empty)))

	doc.status = "Live"
	doc.save()
	return doc.status


@frappe.whitelist()
def get_classification_values(classification):
	"""Attributes and values of a classification, to copy into another classification."""
	doc = frappe.get_doc("Item Classification", classification)
	doc.check_permission("read")
	return {
		"attributes": [
			{"attribute": row.attribute, "attribute_type": row.attribute_type, "is_mandatory": row.is_mandatory}
			for row in doc.attributes
		],
		"values": [
			{"attribute": row.attribute, "value": row.value, "is_active": row.is_active}
			for row in doc.attribute_values
		],
	}


def get_classification_setup(classification):
	"""Attributes of a classification, used by the Item form: type, mandatory flag, and the Active
	values of each Dropdown list attribute."""
	doc = frappe.get_cached_doc("Item Classification", classification)
	active = {}
	for row in doc.attribute_values:
		if row.is_active:
			active.setdefault(row.attribute, []).append(row.value)
	return {
		"status": doc.status,
		"classification_code": doc.classification_code,
		"naming_rule": doc.naming_rule,
		"attributes": [
			{
				"attribute": row.attribute,
				"attribute_type": row.attribute_type or DROPDOWN,
				"is_mandatory": 1 if row.is_mandatory else 0,
				"allowed_values": ", ".join(active.get(row.attribute, [])) if (row.attribute_type or DROPDOWN) == DROPDOWN else "",
				"values": active.get(row.attribute, []) if (row.attribute_type or DROPDOWN) == DROPDOWN else [],
			}
			for row in sorted(doc.attributes, key=lambda r: (r.sort_order or 0, r.idx or 0))
		],
	}
