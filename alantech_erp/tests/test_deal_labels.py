# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""One word for a Deal in the whole CRM: no text shows "Opportunity" (setup/deal_labels.py).

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_deal_labels
"""

import re

import frappe
from frappe import _

try:  # v16
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase

from alantech_erp.setup.deal_labels import SOURCES, as_deal, execute


class TestDealLabels(TestCase):
	def test_wording(self):
		self.assertEqual(as_deal("Create an Opportunity"), "Create a Deal")
		self.assertEqual(as_deal("Won Opportunities"), "Won Deals")
		self.assertEqual(as_deal("The opportunities you win"), "The deals you win")

	def test_every_source_is_shown_as_deal(self):
		execute()
		frappe.translate.clear_cache()
		for source in SOURCES:
			self.assertEqual(_(source, lang="en").strip(), as_deal(source).strip())

	def test_erpnext_brought_no_new_text(self):
		"""Fails after an ERPNext update with a new text: add it to SOURCES."""
		try:
			with open(frappe.get_app_path("erpnext", "locale", "main.pot"), encoding="utf-8") as f:
				entries = f.read().split("\n\n")
		except FileNotFoundError:
			self.skipTest("ERPNext without its text catalogue")
		texts = set()
		for entry in entries:
			if match := re.search(r'^msgid ((?:".*"\n?)+)', entry, re.M):
				text = "".join(re.findall(r'"(.*)"', match.group(1))).strip()
				if "opportunit" in text.lower():
					texts.add(text)
		self.assertFalse(texts - {s.strip() for s in SOURCES})
