# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Once: Lead Source and Industry offer the same choices as Zoho CRM (read from its Create Lead form, 2026-12-29).

Lead Source is the UTM Source list, Industry the Industry Type list; Lead, Customer and Deal pick from the same
two. Zoho's names are added. ERPNext's own standard names that Zoho does not have are removed only where no
record uses them; a name somebody added is kept. "Other", which the Zoho import gave its customers, becomes
Zoho's "Others". Afterwards the lists are the users' own: names can be added or removed in them as usual.
"""

import frappe

LEAD_SOURCES = (
	"Advertisement",
	"Telemarketing Call",
	"Employee Referral",
	"Customer Referral",
	"consultant referral",
	"Linkedin contact",
	"iTruck campaign",
	"Partner referral",
	"Google search",
	"Email marketing",
	"Sales visit",
	"Seminar Partner",
	"Trade Show",
	"Website contact",
	"Website Chat",
	"DuPont Chief engineers Forum",
)
INDUSTRIES = (
	"Food and Beverages",
	"FMCG",
	"Chemical & Ingredients industry",
	"Steel & Alloy industry",
	"Service industry",
	"Water Bottling",
	"Dairy & Pharma industry",
	"Construction industry",
	"Equipment manufacturer",
	"Packaging industry",
	"Automotive & heavy equipments",
	"Hotels & resorts",
	"Laboratory",
	"OEM",
	"Commercial Building",
	"Others",
)
LISTS = (
	# doctype, field that names the record, Zoho's names, ERPNext's file of standard names
	("UTM Source", "name", LEAD_SOURCES, "marketing_source.txt"),
	("Industry Type", "industry", INDUSTRIES, "industry_type.txt"),
)


def execute():
	from erpnext.setup.setup_wizard.operations.install_fixtures import read_lines

	for doctype, key, names, standard in LISTS:
		if not frappe.db.exists("DocType", doctype):
			continue
		if doctype == "Industry Type" and frappe.db.exists(doctype, "Other"):
			frappe.rename_doc(
				doctype, "Other", "Others", force=True, merge=bool(frappe.db.exists(doctype, "Others")), show_alert=False
			)
		added = [n for n in names if not frappe.db.exists(doctype, n)]
		for name in added:
			frappe.get_doc({"doctype": doctype, key: name}).insert(ignore_permissions=True)
		removed, used = remove_unused(doctype, set(read_lines(standard)) - set(names))
		print(f"{doctype}: {len(added)} added, {len(removed)} unused removed, still in use: {', '.join(used) or '-'}")


def remove_unused(doctype, names):
	removed, used = [], []
	for name in sorted(names):
		if not frappe.db.exists(doctype, name):
			continue
		try:
			frappe.delete_doc(doctype, name, ignore_permissions=True)  # refuses a record that is linked
			removed.append(name)
		except frappe.LinkExistsError:
			frappe.clear_messages()
			used.append(name)
	return removed, used
