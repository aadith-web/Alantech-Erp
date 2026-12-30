# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Industry Type: a Colour for each industry, as Zoho CRM's Industry list has (read from its Create Lead form).

The colour shows with the industry in the lists, in the dropdown and in the field (public/js/industry_colors.js).
Industries on the site get theirs once, by name ("Chemical & Ingredients" is Zoho's "Chemical & Ingredients
industry"); one Zoho does not have, and a new one saved without a colour, gets a colour of its own: the one that
differs most from those in use.
Colours are the users' own afterwards: change them in Industry Type.
"""

import colorsys
import re

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

DOCTYPE = "Industry Type"
FIELD = "alt_color"
FLAG = "alt_industry_colors"
OWN_FLAG = "alt_industry_own_colors"
COLORS = {
	"Food and Beverages": "#5CB3FD",
	"FMCG": "#90A9FD",
	"Chemical & Ingredients industry": "#67C480",
	"Steel & Alloy industry": "#616E88",
	"Service industry": "#FFD6BC",
	"Water Bottling": "#5D4FFB",
	"Dairy & Pharma industry": "#98D681",
	"Construction industry": "#FFC6C6",
	"Equipment manufacturer": "#90A9FD",
	"Packaging industry": "#FD8989",
	"Automotive & heavy equipments": "#C4F0B3",
	"Hotels & resorts": "#F8E199",
	"Laboratory": "#AF38FA",
	"OEM": "#4137BE",
	"Commercial Building": "#F5C72F",
	"Others": "#8A37BE",
}


def _key(name):
	words = re.sub(r"[^a-z0-9]+", " ", (name or "").lower().replace("&", " and ")).split()
	return " ".join(w for w in words if w not in ("industry", "industries"))


ZOHO = {_key(name): color for name, color in COLORS.items()}


def execute():
	"""after_migrate"""
	if not frappe.db.exists("DocType", DOCTYPE):
		return
	if not frappe.db.exists("Custom Field", f"{DOCTYPE}-{FIELD}"):
		create_custom_fields(
			{DOCTYPE: [{"fieldname": FIELD, "label": "Colour", "fieldtype": "Color", "insert_after": "industry"}]}
		)
	_first_colors()
	_own_colors()


def _own_colors():
	"""Once: the industries Zoho does not have were given Zoho's colours again, so several looked the same."""
	if frappe.db.get_default(OWN_FLAG):
		return
	taken = {color.upper() for color in COLORS.values()}
	rows = frappe.get_all(DOCTYPE, fields=["name", FIELD], order_by="name")
	again = [row.name for row in rows if _key(row.name) not in ZOHO and (row[FIELD] or "").upper() in taken]
	for name in again:
		frappe.db.set_value(DOCTYPE, name, FIELD, None, update_modified=False)
	for name in again:
		frappe.db.set_value(DOCTYPE, name, FIELD, color_for(name), update_modified=False)
	frappe.db.set_default(OWN_FLAG, "1")


def _first_colors():
	if frappe.db.get_default(FLAG):
		return
	names = frappe.get_all(DOCTYPE, filters={FIELD: ["is", "not set"]}, pluck="name", order_by="name")
	# Zoho's first, so the others get what is used least
	for name in sorted(names, key=lambda n: _key(n) not in ZOHO):
		frappe.db.set_value(DOCTYPE, name, FIELD, color_for(name), update_modified=False)
	frappe.db.set_default(FLAG, "1")


def color_for(name):
	if _key(name) in ZOHO:
		return ZOHO[_key(name)]
	used = [_lab(c) for c in {*COLORS.values(), *frappe.get_all(DOCTYPE, pluck=FIELD)} if re.fullmatch(r"#[0-9a-fA-F]{6}", c or "")]
	return max(CANDIDATES, key=lambda c: min(sum((a - b) ** 2 for a, b in zip(_lab(c), u, strict=True)) for u in used))


def _lab(color):
	"""CIELAB, where the distance between two colours is how different they look."""
	rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
	r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb)
	x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505
	y = 0.2126 * r + 0.7152 * g + 0.0722 * b
	z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089
	fx, fy, fz = (v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z))
	return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _candidates():
	for hue in range(0, 360, 10):
		for light, saturation in ((0.3, 0.75), (0.45, 0.85), (0.5, 0.4), (0.62, 0.8), (0.78, 0.75)):
			yield "#" + "".join(f"{round(v * 255):02X}" for v in colorsys.hls_to_rgb(hue / 360, light, saturation))


CANDIDATES = tuple(_candidates())


def before_insert(doc, method=None):
	if doc.meta.has_field(FIELD) and not doc.get(FIELD):
		doc.set(FIELD, color_for(doc.industry))


@frappe.whitelist()
def get_colors() -> dict:
	"""{industry: colour} for the desk."""
	if not frappe.get_meta(DOCTYPE).has_field(FIELD):
		return {}
	rows = frappe.get_all(DOCTYPE, filters={FIELD: ["is", "set"]}, fields=["name", FIELD])
	return {row.name: row[FIELD] for row in rows if re.fullmatch(r"#[0-9a-fA-F]{3,8}", row[FIELD] or "")}
