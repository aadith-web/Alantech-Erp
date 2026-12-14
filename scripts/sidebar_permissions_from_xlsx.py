"""Build alantech_erp/setup/sidebar_designation_permissions.json from the sidebar workbook.

Source: Alantech_Sidebar_Designation_Permissions.xlsx (ClickUp 14yr2e5942j), sheet
"Sidebar Permission Matrix". In the workbook, module "HRMS & Payroll" (or "HRMS") is the
"HR & Payroll" sidebar and module "CRM" is the "Sales & CRM" sidebar. Each row is matched to the
shipped sidebar item it names (by link_to, then by label, then by the label without a "(...)"
suffix, e.g. "Home (CRM)"; a Workspace row names the sidebar's only workspace link).
Any non-empty cell is access for that designation; a blank cell is none.

Usage (from the bench folder):
    ./env/bin/python apps/alantech_erp/scripts/sidebar_permissions_from_xlsx.py <workbook.xlsx>
"""

import json
import os
import re
import sys

import openpyxl

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alantech_erp")
OUT = os.path.join(APP, "setup", "sidebar_designation_permissions.json")
SHEET = "Sidebar Permission Matrix"
HR = ("HR & Payroll", "hr_and_payroll/sidebar/hr_&_payroll/hr_&_payroll.json")
CRM = ("Sales & CRM", "sales_and_crm/sidebar/sales_&_crm/sales_&_crm.json")
SIDEBARS = {"HRMS": HR, "HRMS & Payroll": HR, "CRM": CRM}
FIRST_DESIGNATION_COLUMN = 5  # Module, Sidebar Section, Item, Type, Source status, then designations


def sidebar_links(path):
	with open(os.path.join(APP, path)) as f:
		return [i for i in json.load(f)["items"] if i.get("type") == "Link" and i.get("link_to")]


def match(links, item, link_type):
	same_type = [i for i in links if i.get("link_type") == link_type]
	bare = re.sub(r"\s*\(.*\)$", "", item)
	for test in (
		lambda i: i["link_to"] == item,
		lambda i: i.get("label") == item,
		lambda i: i.get("label") == bare,
	):
		found = [i for i in same_type if test(i)]
		if found:
			return found[0]["link_to"]
	if link_type == "Workspace" and len(same_type) == 1:
		return same_type[0]["link_to"]
	return None


def main(workbook):
	ws = openpyxl.load_workbook(workbook, data_only=True)[SHEET]
	rows = [r for r in ws.iter_rows(values_only=True) if any(c not in (None, "") for c in r)]
	designations = [d for d in rows[0][FIRST_DESIGNATION_COLUMN:] if d]

	out = {
		"_source": f"{os.path.basename(workbook)} > {SHEET} (ClickUp 14yr2e5942j)",
		"designations": designations,
		"sidebars": {name: [] for name, _path in SIDEBARS.values()},
	}
	unmatched = []
	for row in rows[1:]:
		module, section, item, link_type, status = row[:FIRST_DESIGNATION_COLUMN]
		if module not in SIDEBARS:
			continue
		sidebar, path = SIDEBARS[module]
		link_to = match(sidebar_links(path), item, link_type)
		if not link_to:
			unmatched.append(f"{module}: {item} ({link_type})")
			continue
		cells = row[FIRST_DESIGNATION_COLUMN:FIRST_DESIGNATION_COLUMN + len(designations)]
		out["sidebars"][sidebar].append({
			"section": section,
			"item": item,
			"link_type": link_type,
			"link_to": link_to,
			"in_source": status in ("Mapped", "In source matrix"),
			"designations": {d: str(v).strip() for d, v in zip(designations, cells) if str(v or "").strip()},
		})

	with open(OUT, "w") as f:
		json.dump(out, f, indent=1, ensure_ascii=False)
		f.write("\n")
	print(f"wrote {OUT}: " + ", ".join(f"{k} {len(v)} items" for k, v in out["sidebars"].items()))
	if unmatched:
		print("not on the shipped sidebar (skipped):", "; ".join(unmatched))


if __name__ == "__main__":
	main(sys.argv[1])
