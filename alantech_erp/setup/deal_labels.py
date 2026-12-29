"""Show "Deal" instead of "Opportunity" everywhere in the CRM: forms, sections, lists, reports,
dashboards, buttons and messages. "Deal" is the only word users see for it.

The doctype stays "Opportunity" underneath (ERPNext and the code use that name). Each ERPNext text
is replaced through a Translation record for English (exact match on the text), with the wording
from as_deal(). Our own texts (alantech_erp, alantech_branding) say Deal in the code itself.

tests/test_deal_labels.py fails when an ERPNext update brings a text that is not in SOURCES.

Runs after migrate (hooks.py after_migrate); re-running only updates the records.
"""

import re

import frappe

LANG = "en"

# Texts as written in ERPNext that name the Opportunity
SOURCES = (
	# doctypes, fields, sections, buttons, reports, charts and number cards
	"Opportunity",
	"Opportunities",
	"Create Opportunity",
	"Opportunity From",
	"Opportunity Owner",
	"Opportunity Type",
	"Opportunity Date",
	"Opportunity Amount",
	"Opportunity Amount (Company Currency)",
	"Opportunity Value",
	"Opportunity Item",
	"Opportunity Lost Reason",
	"Opportunity Lost Reason Detail",
	"Opportunity Pipeline",
	"Close Replied Opportunity After Days",
	"Enable Opportunity Creation from Contact Us",
	"Opportunity Summary by Sales Stage",
	"Opportunity Trends",
	"Won Opportunities",
	"Won Opportunity (Last 1 Month)",
	"Open Opportunity",
	"New Opportunity (Last 1 Month)",
	"Lost Opportunity",
	"First Response Time for Opportunity",
	"Opportunities via Campaigns",
	"Territory Wise Opportunity Count",
	"Declare opportunities lost one at a time",
	"Opportunities by Campaign",
	"Opportunities by Medium",
	"Opportunities by Source",
	"Opportunity Source",
	"Opportunity Summary by Sales Stage ",
	"Prospect Opportunity",
	"Sales Opportunities by Campaign",
	"Sales Opportunities by Medium",
	"Sales Opportunities by Source",
	# messages and descriptions
	"All the Comments and Emails will be copied from one document to another newly created document(Lead -> Opportunity -> Quotation) throughout the CRM documents.",
	"Auto close Opportunity Replied after the no. of days mentioned above",
	"Cannot enable Opportunity creation from Contact Us because the Contact Us form is disabled.",
	"Customer {0} already exists for this Opportunity",
	"How leads, opportunities and appointments work.",
	"How many opportunities each territory brings in.",
	"Lost Reasons are required in case opportunity is Lost.",
	"New opportunities coming in each week.",
	"Opportunity From must be one of {0}",
	"Opportunity {0} created",
	"Opportunity {0} is already for a Customer",
	"Status {0} is set from the Opportunity's Quotations",
	"The opportunities you win each month.",
	"The value of opportunities you win in each territory.",
	"Update the modified timestamp on new communications received in Lead & Opportunity.",
	"Which campaigns bring in your opportunities.",
	"{0} is set from the opportunity's quotations",
	# saved in Alantech Home Settings by earlier versions of alantech_branding
	"Open Opportunities",
	"Leads, Opportunities, Quotes & Sales",
)


def as_deal(text):
	"""The text with Opportunity / opportunities written as Deal / deals."""
	if text == "Opportunity Source":
		return "Lead Source"  # a report filter on the same list (setup/lead_source_labels.py)
	text = re.sub(r"\b([Aa])n (?=[Oo]pportunit)", r"\1 ", text)
	for old, new in (("Opportunities", "Deals"), ("opportunities", "deals"), ("Opportunity", "Deal"), ("opportunity", "deal")):
		text = text.replace(old, new)
	return text


def execute():
	for source in SOURCES:
		_upsert(source, as_deal(source))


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
