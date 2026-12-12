# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

"""Pure checks of the raw material item code and name rules (no database needed)."""

import unittest
from types import SimpleNamespace

from alantech_erp.setup.item_classification import (
	format_item_code,
	invalid_values,
	missing_mandatory,
	next_serial,
	render_item_name,
	value_signature,
)


def row(attribute, value="", is_mandatory=0):
	return SimpleNamespace(attribute=attribute, value=value, is_mandatory=is_mandatory)


class TestItemClassificationRules(unittest.TestCase):
	def test_name_rule_fills_tokens(self):
		name = render_item_name(
			"{Micro Category} {Concentration / Spec} {Liquid / Solid}",
			{"Micro Category": "Hydro Chloric Acid", "Concentration / Spec": "35%", "Liquid / Solid": "Liquid"},
		)
		self.assertEqual(name, "Hydro Chloric Acid 35% Liquid")

	def test_name_rule_accepts_angle_brackets(self):
		name = render_item_name("<Micro Category> <Size>", {"Micro Category": "Bolt", "Size": "10 mm"})
		self.assertEqual(name, "Bolt 10 mm")

	def test_name_rule_drops_empty_tokens(self):
		name = render_item_name("{Micro Category} {Size}", {"Micro Category": "Hydro Chloric Acid"})
		self.assertEqual(name, "Hydro Chloric Acid")

	def test_name_rule_without_rule_is_blank(self):
		self.assertEqual(render_item_name("", {"Micro Category": "Bolt"}), "")

	def test_item_code_has_eleven_digit_serial(self):
		self.assertEqual(format_item_code("CHACHC", 3), "CHACHC00000000003")

	def test_next_serial_ignores_other_prefixes(self):
		codes = ["CHACHC00000000001", "CHACHC00000000007", "CHACHCX", "CHCICI00000000099"]
		self.assertEqual(next_serial(codes, "CHACHC"), 8)

	def test_next_serial_starts_at_one(self):
		self.assertEqual(next_serial([], "CHACHC"), 1)

	def test_missing_mandatory_attributes(self):
		setup = [row("Size", is_mandatory=1), row("Finish", is_mandatory=0), row("MOC", is_mandatory=1)]
		entries = [row("Size", "10 mm"), row("MOC", "  ")]
		self.assertEqual(missing_mandatory(setup, entries), ["MOC"])

	def test_value_outside_allowed_list_is_refused(self):
		allowed = {"Size": {"10 mm", "12 mm"}}
		self.assertEqual(invalid_values(allowed, [row("Size", "14 mm")]), [("Size", "14 mm")])
		self.assertEqual(invalid_values(allowed, [row("Size", "12 MM")]), [])

	def test_attribute_without_allowed_list_takes_any_value(self):
		self.assertEqual(invalid_values({}, [row("Finish", "Galvanised")]), [])

	def test_duplicate_signature_ignores_case_and_blanks(self):
		first = value_signature([("Size", "10 MM"), ("MOC", "SS 304"), ("Finish", " ")])
		second = value_signature([("MOC", "ss 304"), ("Size", "10 mm")])
		self.assertEqual(first, second)
		self.assertNotEqual(first, value_signature([("Size", "12 mm"), ("MOC", "SS 304")]))


if __name__ == "__main__":
	unittest.main()
