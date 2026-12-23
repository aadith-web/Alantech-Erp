# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Sales Order: the Order Type list (Export, Project, International, Trading, Service Sales Order).

ERPNext gives its own types a meaning: for "Sales" the Delivery Date is mandatory, and an order must have
the type of its Quotation (whose types stay Sales / Maintenance). For these types:
  - the Delivery Date rules are those of "Sales" (AlantechSalesOrder, public/js/sales_order.js)
  - the Quotation's type is not compared; an order made from a Quotation starts without a type, to be picked
  - submitted orders that still have an old type can be updated as before; a draft needs a new type

execute() runs after migrate. A type added to the list on the site (Customize Form) is kept.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ORDER_TYPES = (
	"Export Sales Order",
	"Project Sales Order",
	"International Sales Order",
	"Trading Sales Order",
	"Service Sales Order",
)
ERPNEXT_TYPES = ("Sales", "Maintenance", "Shopping Cart")


def execute():
	df = frappe.get_meta("Sales Order").get_field("order_type")
	if set(ORDER_TYPES) <= set((df.options or "").split("\n")):
		return
	for prop, value, prop_type in (("options", "\n".join(("", *ORDER_TYPES)), "Text"), ("default", "", "Text")):
		make_property_setter("Sales Order", "order_type", prop, value, prop_type, validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Sales Order")


def after_mapping(doc, method=None, source=None):
	"""Made from a Quotation: its type (Sales) is not in the list, so the user picks one."""
	if doc.order_type in ERPNEXT_TYPES:
		doc.order_type = None


class AlantechSalesOrder:
	"""Added to ERPNext's Sales Order (hooks.py extend_doctype_class)."""

	def validate_delivery_date(self):
		if not self.order_type or self.order_type in ERPNEXT_TYPES:
			return super().validate_delivery_date()
		order_type, self.order_type = self.order_type, "Sales"
		try:
			super().validate_delivery_date()
		finally:
			self.order_type = order_type

	def validate_sales_mntc_quotation(self):
		"""Not compared: an order has other types than its Quotation."""

	def _validate_selects(self):
		if getattr(self, "_action", None) != "update_after_submit" or self.order_type not in ERPNEXT_TYPES:
			return super()._validate_selects()
		order_type, self.order_type = self.order_type, None  # submitted before the new list
		try:
			super()._validate_selects()
		finally:
			self.order_type = order_type
