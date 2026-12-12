# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Item Attribute: a name only (Size, Rating, MOC...). Values are set per Item Classification."""

import frappe
from frappe import _
from frappe.model.document import Document


class ItemAttribute(Document):
	def validate(self):
		self.attribute_name = (self.attribute_name or "").strip()
		if not self.attribute_name:
			frappe.throw(_("Attribute Name is required."))

	def on_trash(self):
		if frappe.db.exists("Item Classification Attribute", {"attribute": self.name}):
			frappe.throw(_("{0} is used by an Item Classification.").format(self.name))
