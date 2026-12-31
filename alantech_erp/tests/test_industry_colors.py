# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
import frappe
from frappe.tests import IntegrationTestCase

from alantech_erp.setup import industry_colors as ic


class TestIndustryColors(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_zoho_names_loosely(self):
		self.assertEqual(ic.color_for("Chemical & Ingredients"), "#67C480")
		self.assertEqual(ic.color_for("chemical and ingredients industry"), "#67C480")
		self.assertEqual(ic.color_for("Food and Beverages"), "#5CB3FD")

	def test_every_industry_has_one(self):
		names = set(frappe.get_all(ic.DOCTYPE, pluck="name"))
		self.assertEqual(names - set(ic.get_colors()), set())

	def test_a_new_industry_gets_one_and_a_chosen_one_is_kept(self):
		taken = set(ic.get_colors().values())
		doc = frappe.get_doc({"doctype": ic.DOCTYPE, "industry": "TEST-IC One"}).insert()
		self.assertRegex(doc.get(ic.FIELD), "^#[0-9A-F]{6}$")
		self.assertNotIn(doc.get(ic.FIELD), taken | set(ic.COLORS.values()))
		doc = frappe.get_doc({"doctype": ic.DOCTYPE, "industry": "TEST-IC Two", ic.FIELD: "#123456"}).insert()
		self.assertEqual(ic.get_colors()["TEST-IC Two"], "#123456")
