"""Once: the complete Zoho CRM import (sales/zoho_import.py) on a site with zoho_import_bundled set.

Order: masters (Lead Source, Sales Person, Sales Stage, Industry Type "Other"), leads, customers, deals,
then the lead-to-customer links. Every step skips rows already on the site (Leads and Deals by Zoho Record
Id, Customers by name), so a site that already has part of the data gets only what is missing.
Problems are written to the Error Log, and the summary is printed in the migrate output.

Without zoho_import_bundled in site_config this patch does nothing.
"""

import frappe

from alantech_erp.sales.zoho_import import create_master_data, link_leads_to_customers, run

FILES = {
	"leads": frappe.get_app_path("alantech_erp", "zoho_import", "leads.xlsx"),
	"customers": frappe.get_app_path("alantech_erp", "zoho_import", "customers.xlsx"),
	"deals": frappe.get_app_path("alantech_erp", "zoho_import", "deals.xlsx"),
}


def execute():
	if not frappe.conf.get("zoho_import_bundled"):
		return

	print("Zoho CRM masters:", create_master_data(FILES))

	for kind in ("leads", "customers", "deals"):
		report = run(kind, FILES[kind], dry_run=0, customers_path=FILES["customers"])
		if report["failed"]:
			frappe.log_error(
				title=f"Zoho CRM full import: {kind}",
				message=frappe.as_json({k: v for k, v in report.items() if k != "errors"} | {"errors": report["errors"][:200]}),
			)
		print(
			f"Zoho CRM {kind}: {report['created']} created, {report['skipped']} already there, "
			f"{report['failed']} failed, {len(report['warnings'])} warnings"
		)

	links = link_leads_to_customers(dry_run=0)
	print(f"Zoho CRM lead links: {links['linked']} linked (email {links['by_email']}, name {links['by_name']}, mobile {links['by_mobile']})")
