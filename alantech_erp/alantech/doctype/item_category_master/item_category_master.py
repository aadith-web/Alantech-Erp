# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Item Category Master: the three-level tree used to code raw material items.

Category (e.g. Chemicals, code CH) > Sub Category (Acid, AC) > Micro Category (Hydro Chloric Acid, HC).
The codes of the three levels are joined into the item code prefix (CH + AC + HC = CHACHC).
A Category also holds its attributes (every classification under it uses them) and the Item Name Rule.
"""

import re

import frappe
from frappe import _
from frappe.model.document import Document

LEVEL_FOR_PARENT = {
	None: "Category",
	"Category": "Sub Category",
	"Sub Category": "Micro Category",
}
CODE_PATTERN = re.compile(r"^[A-Z0-9]{2}$")


def ensure_item_attribute(name):
	"""Add the attribute name to the Item Attribute list if it is not there yet (names are shared)."""
	if not frappe.db.exists("Item Attribute", name):
		frappe.get_doc({"doctype": "Item Attribute", "attribute_name": name}).insert(ignore_permissions=True)


class ItemCategoryMaster(Document):
	def autoname(self):
		# the record is named after the category name (Chemicals, Acid, Hydro Chloric Acid) so lists and
		# links show a readable ID; a name used elsewhere gets its parent in brackets
		name = (self.category_name or "").strip()
		if not name:
			frappe.throw(_("Enter the name."))
		if frappe.db.exists("Item Category Master", name):
			parent = None
			if self.parent_item_category:
				parent = frappe.db.get_value("Item Category Master", self.parent_item_category, "category_name")
			name = f"{name} ({parent or self.code})"
		self.name = name

	def validate(self):
		self.code = (self.code or "").strip().upper()
		if not CODE_PATTERN.match(self.code):
			frappe.throw(_("The 2-character code must be two letters or digits, e.g. CH."))
		self.set_level()
		self.validate_unique_code()
		if self.level != "Category":
			self.naming_rule = None
		self.validate_category_attributes()

	def validate_category_attributes(self):
		"""Attributes belong to a Category: every Classification under it uses them."""
		if self.level != "Category":
			self.category_attributes = []
			return
		seen = set()
		for index, row in enumerate(self.category_attributes or [], start=1):
			row.attribute = (row.attribute or "").strip()
			if not row.attribute:
				frappe.throw(_("Row #{0}: enter the Attribute name.").format(index))
			if row.attribute.lower() in seen:
				frappe.throw(_("Row #{0}: attribute {1} is listed twice.").format(index, row.attribute))
			seen.add(row.attribute.lower())
			ensure_item_attribute(row.attribute)
			row.attribute_type = row.attribute_type or "Dropdown list"
			row.sort_order = row.sort_order or index

	def set_level(self):
		parent_level = None
		if self.parent_item_category:
			parent_level = frappe.db.get_value("Item Category Master", self.parent_item_category, "level")
			if parent_level is None:
				frappe.throw(_("Under {0} does not exist.").format(self.parent_item_category))
		if parent_level not in LEVEL_FOR_PARENT:
			frappe.throw(_("A Micro Category cannot have children."))
		self.level = LEVEL_FOR_PARENT[parent_level]

	def validate_unique_code(self):
		filters = {"code": self.code, "parent_item_category": self.parent_item_category or ["is", "not set"]}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		if frappe.db.exists("Item Category Master", filters):
			frappe.throw(_("Code {0} is already used under this {1}.").format(self.code, self.level))

	def on_trash(self):
		if frappe.db.exists("Item Category Master", {"parent_item_category": self.name}):
			frappe.throw(_("Delete the children of {0} first.").format(self.category_name))
		if frappe.db.exists("Item Classification", {"micro_category": self.name}):
			frappe.throw(_("{0} is used by an Item Classification.").format(self.category_name))
