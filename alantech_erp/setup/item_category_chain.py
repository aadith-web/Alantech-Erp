# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Create a Category with many Sub Categories and Micro Categories in one go (Item Category Master list dialog).

The dialog sends the Category once, one row per Sub Category, one row per Micro Category (each naming
its Sub Category), and the Attributes. Each level is reused if it already exists under the same parent, so the same
entry can be submitted again without duplicates. Every level is saved through the normal Item Category
Master validation, and one failing row rolls back the whole entry.
"""

import frappe
from frappe import _


@frappe.whitelist()
def create_category_chain(
	category_name,
	category_code,
	naming_rule=None,
	rows=None,
	micro_rows=None,
	attributes=None,
	classification_values=None,
):
	category_name = (category_name or "").strip()
	if not category_name:
		frappe.throw(_("Enter the Category name."))

	rows = non_empty_rows(rows)
	micro_rows = non_empty_rows(micro_rows)
	attributes = non_empty_rows(attributes, key="attribute")

	category = get_or_create_level("Category", category_name, None, category_code, naming_rule, attributes)

	# Sub Categories first, so the Micro Categories table can refer to them by name
	for index, row in enumerate(rows, start=1):
		sub_name = (row.get("sub_category_name") or "").strip()
		if not sub_name:
			frappe.throw(_("Sub Category row {0}: enter the Sub Category name.").format(index))
		get_or_create_level("Sub Category", sub_name, category, row.get("sub_category_code"))

	micro_categories = 0
	micro_names = {}  # (Sub Category, Micro Category) -> Item Category Master name
	for index, row in enumerate(micro_rows, start=1):
		sub_name = (row.get("sub_category_name") or "").strip()
		micro_name = (row.get("micro_category_name") or "").strip()
		if not sub_name or not micro_name:
			frappe.throw(_("Micro Category row {0}: enter the Sub Category and the Micro Category.").format(index))

		sub = frappe.db.get_value(
			"Item Category Master",
			{"category_name": sub_name, "parent_item_category": category, "level": "Sub Category"},
			"name",
		)
		if not sub:
			frappe.throw(
				_("Micro Category row {0}: {1} is not a Sub Category under {2}. Add it in the Sub Categories table.").format(
					index, sub_name, category_name
				)
			)
		micro_names[(sub_name, micro_name)] = get_or_create_level(
			"Micro Category", micro_name, sub, row.get("micro_category_code")
		)
		micro_categories += 1

	made, skipped = create_classifications(non_empty_rows(classification_values), micro_names)

	return {
		"category": category,
		"sub_categories": len(rows),
		"micro_categories": micro_categories,
		"classifications": made,
		"classifications_skipped": skipped,
	}


def create_classifications(values, micro_names):
	"""One Draft Item Classification per Micro Category, named after it, with the Allowed Values given for it.
	A Micro Category that already has a classification is skipped and counted."""
	values_by_label = {}
	for value in values:
		values_by_label.setdefault((value.get("micro_category_name") or "").strip(), []).append(value)

	made = skipped = 0
	for (sub, micro), micro_id in micro_names.items():
		if frappe.db.exists("Item Classification", {"micro_category": micro_id}):
			skipped += 1
			continue
		label = f"{sub} > {micro}"
		doc = frappe.get_doc({
			"doctype": "Item Classification",
			"classification_name": micro,
			"micro_category": micro_id,
			"status": "Draft",
			"attribute_values": [
				{
					"attribute": value.get("attribute"),
					"value": (value.get("value") or "").strip(),
					"is_active": 1 if value.get("is_active", 1) else 0,
				}
				for value in values_by_label.get(label, [])
				if value.get("attribute") and (value.get("value") or "").strip()
			],
		})
		doc.insert()
		made += 1
	return made, skipped


def non_empty_rows(rows, key=None):
	"""Table rows from the dialog, without blank lines. key: keep only rows that have a value in this field."""
	if isinstance(rows, str):
		rows = frappe.parse_json(rows) or []
	rows = [row for row in (rows or []) if any(str(value or "").strip() for value in row.values())]
	if key:
		rows = [row for row in rows if str(row.get(key) or "").strip()]
	return rows


def get_or_create_level(level, name, parent, code, naming_rule=None, attributes=None):
	"""Name of the record with this name under this parent, created if it does not exist yet.

	Attributes apply to a Category only. On an existing Category, attributes not yet listed are added.
	"""
	filters = {"category_name": name, "parent_item_category": parent or ["is", "not set"]}
	existing = frappe.db.get_value("Item Category Master", filters, ["name", "code", "naming_rule"], as_dict=True)
	if existing:
		if code and (code or "").strip().upper() != existing.code:
			frappe.throw(
				_("{0} already exists with code {1}. Use that code, or pick another name.").format(name, existing.code)
			)
		if level == "Category":
			# editing a chain: the rule from the dialog replaces the stored one; attributes are added, not removed
			if naming_rule is not None and (naming_rule or None) != (existing.naming_rule or None):
				frappe.db.set_value("Item Category Master", existing.name, "naming_rule", naming_rule or None)
			if attributes:
				add_missing_attributes(existing.name, attributes)
		return existing.name

	doc = frappe.get_doc({
		"doctype": "Item Category Master",
		"category_name": name,
		"parent_item_category": parent,
		"code": code,
		"naming_rule": naming_rule if level == "Category" else None,
		"category_attributes": attribute_rows(attributes) if level == "Category" else [],
	})
	doc.insert()
	return doc.name


def attribute_rows(attributes):
	return [
		{
			"attribute": (row.get("attribute") or "").strip(),
			"attribute_type": row.get("attribute_type") or "Dropdown list",
			"is_mandatory": 1 if row.get("is_mandatory") else 0,
		}
		for row in (attributes or [])
	]


def add_missing_attributes(category_name, attributes):
	doc = frappe.get_doc("Item Category Master", category_name)
	listed = {(row.attribute or "").strip().lower() for row in doc.category_attributes}
	missing = [row for row in attribute_rows(attributes) if row["attribute"].lower() not in listed]
	if not missing:
		return
	for row in missing:
		doc.append("category_attributes", row)
	doc.save()


@frappe.whitelist()
def get_category_chain(category):
	"""The Category with its Sub Categories, Micro Categories, attributes and Item Name Rule, for the chain dialog."""
	doc = frappe.get_doc("Item Category Master", category)
	if doc.level != "Category":
		frappe.throw(_("Pick a Category to edit its chain."))
	doc.check_permission("read")

	subs = frappe.get_all(
		"Item Category Master",
		filters={"parent_item_category": doc.name, "level": "Sub Category"},
		fields=["name", "category_name", "code"],
		order_by="creation asc",
	)
	micro_rows = []
	for sub in subs:
		micros = frappe.get_all(
			"Item Category Master",
			filters={"parent_item_category": sub.name, "level": "Micro Category"},
			fields=["category_name", "code"],
			order_by="creation asc",
		)
		micro_rows += [
			{"sub_category_name": sub.category_name, "micro_category_name": m.category_name, "micro_category_code": m.code}
			for m in micros
		]

	return {
		"category_name": doc.category_name,
		"category_code": doc.code,
		"naming_rule": doc.naming_rule or "",
		"rows": [{"sub_category_name": s.category_name, "sub_category_code": s.code} for s in subs],
		"micro_rows": micro_rows,
		"attributes": [
			{"attribute": row.attribute, "attribute_type": row.attribute_type, "is_mandatory": row.is_mandatory}
			for row in doc.category_attributes
		],
	}
