"""Show "Deal" instead of "Opportunity" on the forms, sections, reports and dashboards.

The doctype stays "Opportunity" underneath (ERPNext and the code use that name). Each user-facing
label is replaced through a Translation record for English (exact match on the label text), so
form titles, field labels, section headings, buttons, report and chart names all show "Deal".

Runs after migrate (hooks.py after_migrate); re-running only updates the records.
"""

import frappe

LANG = "en"

# Label text as written in ERPNext / alantech_erp  ->  shown as
DEAL_LABELS = {
	# doctype name, plural, and the link / tab / section labels that use it
	"Opportunity": "Deal",
	"Opportunities": "Deals",
	"Create Opportunity": "Create Deal",
	# Opportunity form fields and sections
	"Opportunity From": "Deal From",
	"Opportunity Owner": "Deal Owner",
	"Opportunity Type": "Deal Type",
	"Opportunity Date": "Deal Date",
	"Opportunity Amount": "Deal Amount",
	"Opportunity Amount (Company Currency)": "Deal Amount (Company Currency)",
	"Opportunity Value": "Deal Value",
	"Opportunity Item": "Deal Item",
	"Opportunity Lost Reason": "Deal Lost Reason",
	"Opportunity Lost Reason Detail": "Deal Lost Reason Detail",
	"Opportunity Pipeline": "Deal Pipeline",
	# CRM Settings
	"Close Replied Opportunity After Days": "Close Replied Deal After Days",
	"Enable Opportunity Creation from Contact Us": "Enable Deal Creation from Contact Us",
	# reports, charts and number cards
	"Opportunity Summary by Sales Stage": "Deal Summary by Sales Stage",
	"Opportunity Trends": "Deal Trends",
	"Won Opportunities": "Won Deals",
	"Won Opportunity (Last 1 Month)": "Won Deal (Last 1 Month)",
	"Open Opportunity": "Open Deal",
	"New Opportunity (Last 1 Month)": "New Deal (Last 1 Month)",
	"Lost Opportunity": "Lost Deal",
	"First Response Time for Opportunity": "First Response Time for Deal",
	"Opportunities via Campaigns": "Deals via Campaigns",
	"Territory Wise Opportunity Count": "Territory Wise Deal Count",
}


def execute():
	for source, translated in DEAL_LABELS.items():
		_upsert(source, translated)


def _upsert(source, translated):
	name = frappe.db.get_value(
		"Translation", {"source_text": source, "language": LANG, "context": ["is", "not set"]}, "name"
	)
	if name:
		if frappe.db.get_value("Translation", name, "translated_text") != translated:
			frappe.db.set_value("Translation", name, "translated_text", translated, update_modified=False)
		return
	frappe.get_doc(
		{
			"doctype": "Translation",
			"language": LANG,
			"source_text": source,
			"translated_text": translated,
		}
	).insert(ignore_permissions=True)
