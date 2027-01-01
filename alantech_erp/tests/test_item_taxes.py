import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from alantech_erp.sales.item_taxes import (
	DOCTYPES,
	get_item_tax_info,
	get_item_tax_template,
	get_tax_lines,
	has_india_compliance,
)
from alantech_erp.setup.item_tax_form import PANEL, new_order



def gstin(state, serial):
	from india_compliance.gst_india.utils import validate_gstin_check_digit

	for char in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
		number = f"{state}AAACT{serial:04d}A1Z{char}"
		try:
			validate_gstin_check_digit(number)
			return number
		except Exception:
			continue


class TestForms(IntegrationTestCase):
	def test_total_below_the_items(self):
		for doctype in DOCTYPES:
			meta = frappe.get_meta(doctype)
			names = [df.fieldname for df in meta.fields]
			breaks = [df.fieldname for df in meta.fields if df.fieldtype in ("Section Break", "Tab Break")]
			section = PANEL[doctype][0]
			after = next(b for b in breaks if names.index(b) > names.index("items"))
			self.assertEqual(after, section, doctype)
			self.assertEqual(breaks[breaks.index(section) + 1], "taxes_section", doctype)
			self.assertEqual(len(names), len(set(names)), doctype)
			self.assertTrue(meta.get_field("taxes_and_charges").hidden, doctype)
			row = frappe.get_meta(f"{doctype} Item").get_field("item_tax_template")
			self.assertEqual((row.label, row.in_list_view, row.hidden), ("Tax", 1, 0), doctype)

	def test_no_field_is_lost(self):
		fields = [
			("s", "Section Break"), ("items", "Table"), ("q", "Section Break"), ("total_qty", "Float"), ("total", "Currency"),
			("taxes_section", "Section Break"), ("taxes", "Table"), ("site_field", "Data"), ("totals", "Section Break"),
			("grand_total", "Currency"), ("c", "Column Break"), ("end", "Tab Break"),
		]
		order = new_order(fields, "totals", "c")
		self.assertEqual(sorted(order), sorted(name for name, _type in fields))
		self.assertEqual(order[1:7], ["items", "totals", "c", "total", "grand_total", "taxes_section"])
		self.assertEqual(new_order([(f, dict(fields)[f]) for f in order], "totals", "c"), order)

	def test_tax_of_an_item(self):
		template = frappe.get_all("Item Tax Template", pluck="name", limit=2)
		self.assertTrue(template)  # VAT 5% at least (setup/vat_template.py)
		item = frappe.get_doc({"doctype": "Item", "item_code": "ALT-TAX-ITEM", "item_group": frappe.get_all("Item Group", {"is_group": 0}, pluck="name")[0],
			"stock_uom": "Nos", "is_stock_item": 0, "alt_item_tax": template[0]})
		item.flags.ignore_mandatory = True
		if has_india_compliance():
			item.gst_hsn_code = frappe.get_all("GST HSN Code", pluck="name", limit=1)[0]
		item.insert()
		self.assertEqual([row.item_tax_template for row in item.taxes], [template[0]])
		item.taxes[0].item_tax_template = template[-1]
		item.save()
		self.assertEqual(item.alt_item_tax, template[-1])
		item.alt_item_tax = None
		item.save()
		self.assertFalse(item.taxes)

	def test_discount_on_is_in_the_panel(self):
		for doctype in DOCTYPES:
			meta = frappe.get_meta(doctype)
			names = [df.fieldname for df in meta.fields]
			field = meta.get_field("apply_discount_on")
			self.assertEqual((field.hidden, field.label), (0, "Discount On"), doctype)
			self.assertEqual(names.index("apply_discount_on"), names.index("discount_amount") + 1, doctype)

	def test_picked_tax_stays_when_the_price_changes(self):
		from erpnext.stock.get_item_details import get_item_tax_template as standard

		company = frappe.get_all("Company", {"is_group": 0}, pluck="name")[0]
		copies = []
		for title in ("ALT Own Tax", "ALT Picked Tax"):
			copy = frappe.copy_doc(frappe.get_doc("Item Tax Template", {"company": company, "disabled": 0}))
			copy.title = title
			copies.append(copy.insert().name)
		own, picked = copies
		item = frappe.get_doc("Item", frappe.get_all("Item", {"disabled": 0, "has_variants": 0}, pluck="name")[0])
		item.set("taxes", [{"item_tax_template": own}])
		item.flags.ignore_mandatory = True
		item.save()
		ctx = {"item_code": item.name, "company": company, "transaction_date": nowdate(), "base_net_rate": 100}
		self.assertEqual(standard(frappe._dict(ctx, item_tax_template=picked)), own)  # ERPNext puts it back
		self.assertEqual(get_item_tax_template({**ctx, "item_tax_template": picked}), picked)
		self.assertEqual(get_item_tax_template(ctx), own)
		doc = {"company": company, "doctype": "Quotation", "taxes": []}
		info = get_item_tax_info(doc, "", [[item.name, "a"], [item.name, "b"]], {}, {"a": own, "b": picked})
		self.assertEqual({key: row["item_tax_template"] for key, row in info.items()}, {"a": own})
		frappe.db.set_value("Item Tax Template", picked, "disabled", 1)
		frappe.clear_document_cache("Item Tax Template", picked)
		self.assertEqual(get_item_tax_template({**ctx, "item_tax_template": picked}), own)


@unittest.skipUnless(has_india_compliance(), "India Compliance is not installed")
class TestItemTaxes(IntegrationTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", {"is_group": 0}, pluck="name")[0]
		self.abbr = frappe.get_cached_value("Company", self.company, "abbr")
		self.home = self.address("Company", self.company, gstin(32, 1), "Kerala", "673001", is_your_company_address=1)
		self.item = frappe.get_all("Item", {"is_sales_item": 1, "is_purchase_item": 1, "disabled": 0}, pluck="name")[0]
		self.other = self.make_item("ALT-TAX-OTHER", f"GST 5% - {self.abbr}")

	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_cache()

	def make_item(self, code, tax):
		item = frappe.get_doc({"doctype": "Item", "item_code": code, "item_group": frappe.db.get_value("Item", self.item, "item_group"),
			"stock_uom": "Nos", "is_stock_item": 0, "alt_item_tax": tax, "gst_hsn_code": frappe.get_all("GST HSN Code", pluck="name", limit=1)[0]})
		item.flags.ignore_mandatory = True
		return item.insert().name

	def address(self, doctype, name, number, state, pincode, country="India", **more):
		doc = frappe.get_doc({
			"doctype": "Address", "address_title": f"T {name}", "address_type": "Billing", "address_line1": "1", "city": "X", "country": country,
			"state": state, "pincode": pincode, "gstin": number, "is_primary_address": 1,
			"gst_category": "Registered Regular" if number else "Overseas" if country != "India" else "Unregistered",
			"links": [{"link_doctype": doctype, "link_name": name}], **more,
		})
		doc.flags.ignore_mandatory = True
		return doc.insert().name

	def customer(self, name, number, state=None, pincode=None, country="India"):
		doc = frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company", "alt_tax_type": "Local" if country == "India" else "Overseas",
			"gst_category": "Registered Regular" if number else "Overseas" if country != "India" else "Unregistered", "gstin": number})
		doc.flags.ignore_mandatory = doc.flags.ignore_validate = True
		doc.insert()
		return doc.name, self.address("Customer", doc.name, number, state, pincode, country)

	def quotation(self, party, rows, **more):
		customer, address = party
		doc = frappe.get_doc({
			"doctype": "Quotation", "quotation_to": "Customer", "party_name": customer, "customer_address": address, "company": self.company,
			"company_address": self.home, "currency": "INR", "conversion_rate": 1, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			"items": [{"item_code": code, "qty": 1, "rate": rate, "item_tax_template": f"{tax} - {self.abbr}" if tax else None} for code, rate, tax in rows],
			**more,
		})
		doc.flags.ignore_mandatory = True
		return doc

	def lines(self, doc):
		return {row.account_head.split(" - ")[0]: row.tax_amount for row in doc.taxes}

	def test_in_state(self):
		doc = self.quotation(self.customer("T In", gstin(32, 2), "Kerala", "673002"), [(self.item, 1000, "GST 18%"), (self.other, 1000, "GST 5%")])
		doc.insert()
		self.assertEqual(self.lines(doc), {"Output Tax SGST": 115, "Output Tax CGST": 115})
		self.assertEqual(doc.grand_total, 2230)

	def test_out_of_state_and_changed_address(self):
		party = self.customer("T Out", gstin(29, 3), "Karnataka", "560001")
		doc = self.quotation(party, [(self.item, 1000, "GST 18%")])
		doc.append("taxes", {"charge_type": "Actual", "account_head": f"VAT 5% - {self.abbr}", "description": "Freight", "tax_amount": 100})
		doc.insert()
		self.assertEqual(self.lines(doc), {"Output Tax IGST": 180, "VAT 5%": 100})  # a line made by hand stays
		doc.customer_address = self.address("Customer", party[0], gstin(32, 4), "Kerala", "673003")
		doc.place_of_supply = None
		doc.save()
		self.assertEqual(self.lines(doc), {"Output Tax SGST": 90, "Output Tax CGST": 90, "VAT 5%": 100})

	def test_overseas(self):
		frappe.db.set_single_value("GST Settings", "enable_overseas_transactions", 1)
		party = self.customer("T Dubai", None, "Dubai", None, "United Arab Emirates")
		doc = self.quotation(party, [(self.item, 1000, "GST 18%")])
		doc.insert()
		self.assertEqual((self.lines(doc), doc.grand_total), ({}, 1000))
		self.assertIn("export", get_tax_lines(doc.as_dict())["note"])
		doc.items[0].item_tax_template = f"VAT 5% - {self.abbr}"
		doc.append("items", {"item_code": self.other, "qty": 1, "rate": 1000, "item_tax_template": f"VAT 5% - {self.abbr}"})  # its own tax is GST 5%
		doc.save()
		self.assertEqual((self.lines(doc), doc.grand_total), ({"VAT 5%": 100}, 2100))
		self.assertEqual({row.item_tax_template for row in doc.items}, {f"VAT 5% - {self.abbr}"})
		for row in doc.items:
			row.item_tax_template = f"GST 18% - {self.abbr}"
		doc.save()
		self.assertEqual((self.lines(doc), doc.grand_total), ({}, 2000))  # the VAT line went with the last item

	def test_form_gets_the_same_lines(self):
		doc = self.quotation(self.customer("T Form", gstin(29, 5), "Karnataka", "560001"), [(self.item, 1000, "GST 18%")])
		values = doc.as_dict()
		values.update({"company_gstin": gstin(32, 1), "billing_address_gstin": gstin(29, 5), "gst_category": "Registered Regular"})
		self.assertEqual([row["account_head"] for row in get_tax_lines(values)["taxes"]], [f"Output Tax IGST - {self.abbr}"])
		values.update({"company_gstin": None, "company_address": None})
		answer = get_tax_lines(values)
		self.assertIn("GSTIN", answer["note"] or "")

	def test_purchase(self):
		supplier = frappe.get_doc({"doctype": "Supplier", "supplier_name": "T Supplier", "supplier_group": frappe.get_all("Supplier Group", {"is_group": 0}, pluck="name")[0],
			"gst_category": "Registered Regular", "gstin": gstin(29, 6)})
		supplier.flags.ignore_mandatory = True
		supplier.insert()
		address = self.address("Supplier", supplier.name, gstin(29, 6), "Karnataka", "560001")
		doc = frappe.get_doc({"doctype": "Supplier Quotation", "supplier": supplier.name, "supplier_address": address, "company": self.company,
			"billing_address": self.home, "transaction_date": nowdate(), "currency": "INR", "conversion_rate": 1,
			"items": [{"item_code": self.other, "qty": 1, "rate": 1000, "item_tax_template": f"GST 5% - {self.abbr}"}]})
		doc.flags.ignore_mandatory = True
		doc.insert()
		self.assertEqual(self.lines(doc), {"Input Tax IGST": 50})
