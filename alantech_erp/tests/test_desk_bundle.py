# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""The desk's combined script (scripts/build_desk_bundle.sh): one failing line stops every script after it.

Run:
    bench --site <site> run-tests --module alantech_erp.tests.test_desk_bundle
"""

import os
import re

import frappe

try:  # v16
	from frappe.tests import UnitTestCase as TestCase
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as TestCase


class TestDeskBundle(TestCase):
	def test_no_website_only_calls(self):
		"""frappe.ready is defined on website pages, not in the desk."""
		path = os.path.join(frappe.get_app_path("alantech_erp"), "public", "js", "alantech_desk_bundle.js")
		with open(path, encoding="utf-8") as f:
			self.assertFalse(re.findall(r"^\s*frappe\.ready\(", f.read(), flags=re.M))
