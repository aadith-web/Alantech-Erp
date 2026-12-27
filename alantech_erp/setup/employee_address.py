"""Employee Current Address and Permanent Address: Address, Country, State, City and ZIP Code each.

Personal tab > Address: two columns side by side (one under the other on phones), headed Current
Address and Permanent Address. All fields are optional.

- Address is ERPNext's own current_address / permanent_address; text already in it stays as it is.
- Country, State, City and ZIP Code are custom fields (alt_current_*, alt_permanent_*). Their labels
  say which address they belong to ("Current City"), so Data Import, reports and list filters can
  tell them apart; the form shows the column headings and the short labels (public/js/employee.js,
  alt_address).
- State: a list for India, free text for other countries, as on Address.
- "Current Address Is" / "Permanent Address Is" (ERPNext's) are shown first, above the Address
  (employee.js, alt_address).
- The layout is in public/css/alantech_desk.css (Employee > Address).

Hooked in hooks.py: after_migrate (execute) and jinja (employee_letter_address).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

# (part, short label, field properties), in the order shown
PARTS = (
	("country", "Country", {"fieldtype": "Link", "options": "Country"}),
	("state", "State", {"fieldtype": "Autocomplete"}),
	("city", "City", {"fieldtype": "Data"}),
	("zip_code", "ZIP Code", {"fieldtype": "Data", "length": 20}),
)


def address_fields(kind):
	"""The custom fields of one address ("current" / "permanent"), each after the one before it."""
	fields = []
	after = f"{kind}_address"
	for part, label, properties in PARTS:
		fieldname = f"alt_{kind}_{part}"
		fields.append(
			{"fieldname": fieldname, "label": f"{kind.title()} {label}", "insert_after": after, **properties}
		)
		after = fieldname
	return fields


CUSTOM_FIELDS = {
	"Employee": [
		*address_fields("current"),
		*address_fields("permanent"),
	],
}


def execute():
	"""after_migrate: the custom fields."""
	create_custom_fields(CUSTOM_FIELDS, update=True)


def full_address(employee, kind):
	"""The address as printed: the Address text, then "City, State ZIP", then the Country."""
	address = (employee.get(f"{kind}_address") or "").strip()
	country, state, city, zip_code = (
		(employee.get(f"alt_{kind}_{part}") or "").strip() for part, _label, _properties in PARTS
	)
	place = " ".join(filter(None, [", ".join(filter(None, [city, state])), zip_code]))
	return "\n".join(filter(None, [address, place, country]))


def employee_letter_address(employee):
	"""Jinja, Offer Letter and Appointment Letter: the Current Address, else the Permanent Address.
	A Country alone is not an address: a new employee starts with the system's country."""
	for kind in ("current", "permanent"):
		if (employee.get(f"{kind}_address") or "").strip():
			return full_address(employee, kind)
	for kind in ("current", "permanent"):
		if any(employee.get(f"alt_{kind}_{part}") for part in ("city", "state", "zip_code")):
			return full_address(employee, kind)
	return ""
