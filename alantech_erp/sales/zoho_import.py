"""Import of Zoho CRM exports (xlsx) into the sales flow.

Field alignment (Zoho column -> ERP field):

  customers.xlsx (sheet "Contacts", Zoho Contacts/Accounts export) -> Customer (+ billing Address)
    Display Name / Company Name       customer_name
    Customer Sub Type                 customer_type   business -> Company, individual -> Individual
    First Name / Last Name            first_name / last_name (primary contact)
    EmailID                           email_id
    MobilePhone (else Phone)          mobile_no
    Website                           website
    GST Treatment                     alt_tax_type, gst_category  (business_gst -> Local / Registered Regular,
                                      overseas -> Overseas, consumer / business_none -> Local / Unregistered,
                                      business_registered_composition -> Local / Registered Composition)
    GST Identification Number (GSTIN) gstin
    Currency Code                     default_currency (Overseas customers)
    Billing Attention/Address/Street2/City/State/Code/Country -> billing Address
    Source                            (not mapped)

  Leads_*.xlsx -> Lead
    First Name / Last Name           first_name / last_name
    Company                          company_name
    Email                            email_id
    Mobile / Phone (if exported)     mobile_no
    Lead Source                      source (the Lead Source record is created when missing)
    Lead Owner                       lead_owner (matched by the User's full name)
    Record Id                        notes ("Zoho CRM record: <id>", also the re-run check)

  Deals_*.xlsx -> Opportunity (the app's Deal)
    Deal Name                        title
    Amount                           opportunity_amount
    Stage                            sales_stage (see STAGE_FROM_ZOHO)
    Closing Date                     expected_closing
    Account Name                     party_name (Customer matched by customer_name; import Customers first)
    Deal Owner                       opportunity_owner (matched by the User's full name)
    Created Time                     transaction_date
    Record Id                        notes ("Zoho CRM record: <id>", also the re-run check)

Run it with bench (dry run first: nothing is saved, the report lists what would fail):

  bench --site <site> execute alantech_erp.sales.zoho_import.run --kwargs "{'kind': 'customers', 'path': '/abs/customers.xlsx', 'dry_run': 1}"

Import in this order: leads, customers, deals (a Deal needs its Customer). A row already imported
is skipped on a second run: Leads and Deals by their Zoho Record Id, Customers by Customer Name.
Leads are imported even without Mobile No, Email ID or Lead Source; a repeated email is kept in the note instead. Mobile No is not required on import.
Each row is saved in its own savepoint, so one bad row is reported and the rest still import.
"""

import difflib
import re
from datetime import date, datetime

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate, nowdate

KINDS = ("leads", "customers", "deals")

# Zoho Deal stage -> Deal sales stage (sales/__init__.py). Zoho's pre-quote stages have no quotation yet.
STAGE_FROM_ZOHO = {
	"Qualification": "Quotation Draft",
	"Identify Decision Makers": "Quotation Draft",
	"Proposal/Price Quote": "Quotation Sent",
	"Negotiation/Review": "Quotation Sent",
	"Revised required": "Quotation Revision",
	"Closed Won": "Client Accepted",
	"Closed Lost": "Lost",
	"Closed-Lost to Competition": "Lost",
	"Cancelled": "Lost",
}
DEFAULT_STAGE = "Quotation Draft"

# Zoho GST Treatment -> (alt_tax_type, gst_category)
TAX_FROM_ZOHO = {
	"business_gst": ("Local", "Registered Regular"),
	"business_registered_composition": ("Local", "Registered Composition"),
	"consumer": ("Local", "Unregistered"),
	"business_none": ("Local", "Unregistered"),
	"overseas": ("Overseas", "Overseas"),
}

BLANKS = {"", "none", "null", "-", "nan"}

# Lead has no phone column in the Zoho Leads export; used if it is added to the export
LEAD_MOBILE_COLUMNS = ("Mobile", "Mobile No", "Phone")


# --------------------------------------------------------------------------- reading
def clean(value):
	"""Zoho exports: blank cells, the text "None" and stray spaces -> None."""
	if value is None:
		return None
	if isinstance(value, (datetime, date)):
		return value
	text = cstr(value).strip()
	return None if text.lower() in BLANKS else text


def read_rows(path):
	"""Rows of the first sheet as dicts keyed by the Zoho header. Blank rows skipped."""
	import openpyxl

	ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
	rows = ws.iter_rows(values_only=True)
	header = [cstr(h).strip() for h in next(rows)]
	out = []
	for number, values in enumerate(rows, start=2):
		record = {h: clean(v) for h, v in zip(header, values) if h}
		if any(v is not None for v in record.values()):
			record["_row"] = number
			out.append(record)
	return out


def first_of(record, *columns):
	for column in columns:
		value = clean(record.get(column))
		if value is not None:
			return value
	return None


def mobile_of(record, columns):
	return clean(first_of(record, *columns))


def _mobile(value):
	"""Zoho numbers: "+91-8589052589" kept; "6238500154" (no country code) gets the System Settings country,
	as the app's Mobile fields need one. Left as typed when it cannot be read (the row then reports it)."""
	from alantech_erp.sales.customer_unique import default_region
	from alantech_erp.setup.employee_validation import format_mobile_number, restore_plus_sign
	import phonenumbers

	text = clean(value)
	if not text:
		return None
	text = restore_plus_sign(str(text))
	try:
		return format_mobile_number(text) if text.startswith("+") else format_mobile_number(text, default_region())
	except phonenumbers.NumberParseException:
		return text


# --------------------------------------------------------------------------- helpers
def _set(doc, fieldname, value, required=True):
	"""Set a mapped field. A field missing on the site is a mapping error (raised) unless optional."""
	value = clean(value)
	if value is None:
		return
	if not doc.meta.has_field(fieldname):
		if required:
			frappe.throw(_("Field {0} is not on {1}").format(fieldname, doc.doctype))
		return
	doc.set(fieldname, value)


def _user_by_full_name(name):
	name = clean(name)
	if not name:
		return None
	return frappe.db.get_value("User", {"full_name": name}, "name")


def _ensure_lead_source(source):
	source = clean(source)
	if not source:
		return None
	if not frappe.db.exists("Lead Source", source):
		frappe.get_doc({"doctype": "Lead Source", "source_name": source}).insert(ignore_permissions=True)
	return source


def _record_id(record):
	return clean(record.get("Record Id"))


def _record_note(record):
	"""Description on Lead / Deal: where the row came from, and the Zoho Record Id for the re-run check."""
	record_id = _record_id(record)
	return f"Imported from Zoho CRM. Zoho CRM record: {record_id}" if record_id else None


def _add_note(doc, record):
	"""Lead / Opportunity notes are a table (CRM Note rows), not a text field."""
	note = _record_note(record)
	if note:
		doc.append("notes", {"note": note})


def _already_imported(doctype, record_id):
	if not record_id:
		return False
	return bool(
		frappe.get_all(
			"CRM Note",
			filters={"parenttype": doctype, "note": ["like", f"%Zoho CRM record: {record_id}%"]},
			limit=1,
		)
	)


def _error_text(exc):
	text = str(exc) or exc.__class__.__name__
	return re.sub(r"<[^>]+>", "", text).strip()


# --------------------------------------------------------------------------- customers
def _customer_name(record):
	sub_type = (clean(record.get("Customer Sub Type")) or "").lower()
	if sub_type == "individual":
		name = " ".join(p for p in (clean(record.get("First Name")), clean(record.get("Last Name"))) if p)
		return name or first_of(record, "Display Name", "Company Name")
	return first_of(record, "Display Name", "Company Name")


def map_customer(record, territory, industry, customer_group):
	from alantech_erp.sales import INDIVIDUAL

	sub_type = (clean(record.get("Customer Sub Type")) or "").lower()
	customer_type = INDIVIDUAL if sub_type == "individual" else "Company"
	treatment = (clean(record.get("GST Treatment")) or "").lower()
	tax_type, gst_category = TAX_FROM_ZOHO.get(treatment, (None, None))

	customer = frappe.new_doc("Customer")
	_set(customer, "customer_name", _customer_name(record))
	_set(customer, "customer_type", customer_type)
	_set(customer, "customer_group", customer_group)
	_set(customer, "territory", territory, required=False)
	if customer_type == "Company" and industry:
		_set(customer, "industry", industry, required=False)
	_set(customer, "first_name", record.get("First Name"), required=False)
	_set(customer, "last_name", record.get("Last Name"), required=False)
	_set(customer, "email_id", clean(record.get("EmailID")), required=False)
	_set(customer, "mobile_no", _mobile(mobile_of(record, ("MobilePhone", "Phone"))), required=False)
	_set(customer, "website", record.get("Website"), required=False)
	_set(customer, "tax_id", record.get("GST Identification Number (GSTIN)"), required=False)
	_set(customer, "gstin", record.get("GST Identification Number (GSTIN)"), required=False)
	_set(customer, "gst_category", gst_category, required=False)
	_set(customer, "alt_tax_type", tax_type, required=False)
	if tax_type == "Overseas":
		_set(customer, "default_currency", record.get("Currency Code"), required=False)
	return customer


# Zoho country spellings that the app's Country list does not use
COUNTRY_FROM_ZOHO = {"UAE": "United Arab Emirates", "Abu Dhabi": "United Arab Emirates"}


def _billing_address(record, customer_name):
	line = first_of(record, "Billing Address")
	if not line and not clean(record.get("Billing City")):
		return None
	country = clean(record.get("Billing Country"))
	return {
		"address_title": customer_name,
		"address_type": "Billing",
		"address_line1": line or clean(record.get("Billing City")),
		"address_line2": clean(record.get("Billing Street2")),
		"city": clean(record.get("Billing City")),
		"state": clean(record.get("Billing State")),
		"country": COUNTRY_FROM_ZOHO.get(country, country),
		"pincode": clean(record.get("Billing Code")),
		"phone": clean(record.get("Billing Phone")),
		"links": [{"link_doctype": "Customer", "link_name": customer_name}],
	}


def _contact_for_app(record):
	"""Mobile and email the app accepts, and a note of what it cannot take (kept as a comment, not dropped):
	an invalid mobile, an invalid email, or one another customer already has."""
	from frappe.utils import validate_email_address

	from alantech_erp.sales.customer_unique import email_key, mobile_key
	from alantech_erp.setup.employee_validation import check_mobile_number

	notes = []
	raw_mobile = mobile_of(record, ("MobilePhone", "Phone"))
	mobile = _mobile(raw_mobile)
	if mobile:
		if check_mobile_number(mobile):
			notes.append(f"Mobile as in Zoho: {raw_mobile} (not valid, so not saved)")
			mobile = None
		elif frappe.db.exists("Customer", {"alt_mobile_key": mobile_key(mobile)}):
			notes.append(f"Mobile {mobile} is already used by another customer (not saved here)")
			mobile = None

	raw_email = clean(record.get("EmailID"))
	email = raw_email.lower() if raw_email else None
	if email:
		if not validate_email_address(email):
			notes.append(f"Email as in Zoho: {raw_email} (not valid, so not saved)")
			email = None
		elif frappe.db.exists("Customer", {"alt_email_key": email_key(email)}):
			notes.append(f"Email {email} is already used by another customer (not saved here)")
			email = None
	return mobile, email, notes


OPENING_DATE = "2026-12-14"  # date of the Zoho export; the Opening Balance column is as of this date


def _opening_remark(customer, currency, amount, rate, company_amount, company_currency):
	"""Remark on the opening entry: the balance in the customer's currency and the rate used to post it."""
	if currency == company_currency:
		return f"Opening balance imported from Zoho CRM: {customer} ({currency} {amount:,.2f})"
	return (
		f"Opening balance imported from Zoho CRM: {customer}. "
		f"Original balance {currency} {amount:,.2f} at exchange rate {rate:g} "
		f"= {company_currency} {company_amount:,.2f}"
	)


def _receivable_for_currency(company, currency, company_currency):
	"""The company's receivable account in the given currency; created under the default receivable's parent when missing."""
	default = frappe.get_cached_value("Company", company, "default_receivable_account")
	if currency == company_currency:
		return default
	name = frappe.db.get_value("Account", {"company": company, "account_type": "Receivable", "account_currency": currency, "is_group": 0}, "name")
	if name:
		return name
	abbr = frappe.get_cached_value("Company", company, "abbr")
	parent = frappe.db.get_value("Account", default, "parent_account")
	account = frappe.get_doc({
		"doctype": "Account",
		"account_name": f"Debtors - {currency}",
		"parent_account": parent,
		"company": company,
		"account_type": "Receivable",
		"account_currency": currency,
	}).insert(ignore_permissions=True)
	return account.name


def _ensure_opening_entry(customer, record, ctx):
	"""Zoho 'Opening Balance' -> an opening Journal Entry (no invoice): debit the customer's receivable,
	credit the company's Temporary account. Foreign-currency balances are converted with the file's rate.
	Runs once per customer."""
	amount = frappe.utils.flt(record.get("Opening Balance") or 0)
	if not amount:
		return
	if amount < 0:
		ctx["warnings"].append({"row": record["_row"], "name": customer, "error": _("Negative opening balance {0} not imported").format(amount)})
		return
	already = frappe.db.sql(
		"""select je.name from `tabJournal Entry Account` jea join `tabJournal Entry` je on je.name = jea.parent
		where je.is_opening = 'Yes' and je.docstatus < 2 and jea.party_type = 'Customer' and jea.party = %s limit 1""",
		customer,
	)
	if already:
		return

	company = ctx["company"]
	company_currency = frappe.get_cached_value("Company", company, "default_currency")
	currency = frappe.db.get_value("Customer", customer, "default_currency") or company_currency
	rate = 1
	if currency != company_currency:
		rate = frappe.utils.flt(record.get("Opening Balance Exchange Rate") or 1) or 1
	company_amount = flt(amount * rate, 2)

	receivable = _receivable_for_currency(company, currency, company_currency)
	temp_account = frappe.db.get_value("Account", {"company": company, "account_type": "Temporary", "is_group": 0}, "name")
	if not receivable or not temp_account:
		raise frappe.ValidationError(_("Set the default Receivable account and a Temporary account for {0}").format(company))

	# Customer-currency receivable: the amount is in the customer's currency, the row carries the file's rate
	receivable_amount = amount if receivable != frappe.get_cached_value("Company", company, "default_receivable_account") else company_amount
	entry = frappe.get_doc({
		"doctype": "Journal Entry",
		"voucher_type": "Opening Entry",
		"is_opening": "Yes",
		"multi_currency": 1 if currency != company_currency else 0,
		"company": company,
		"posting_date": OPENING_DATE,
		"user_remark": _opening_remark(customer, currency, amount, rate, company_amount, company_currency),
		"accounts": [
			{"account": receivable, "party_type": "Customer", "party": customer,
			 "debit_in_account_currency": receivable_amount, "exchange_rate": rate},
			{"account": temp_account, "credit_in_account_currency": company_amount, "exchange_rate": 1},
		],
	})
	entry.insert(ignore_permissions=True)
	entry.submit()


def repost_foreign_opening_entries(path, dry_run=1):
	"""Cancels the foreign-currency opening entries (INR-only) and posts them again in the customer's currency."""
	dry_run = cint_bool(dry_run)
	company = frappe.db.get_value("Company", {}, "name")
	company_currency = frappe.get_cached_value("Company", company, "default_currency")
	ctx = {"company": company, "warnings": []}
	by_customer = {}
	for record in read_rows(path):
		n = _customer_name(record)
		if n:
			by_customer[n] = record
	reposted, errors = 0, []
	rows = frappe.db.sql(
		"""select distinct je.name, jea.party from `tabJournal Entry` je join `tabJournal Entry Account` jea on jea.parent = je.name
		where je.is_opening = 'Yes' and je.docstatus = 1 and jea.party_type = 'Customer'""",
		as_dict=True,
	)
	for row in rows:
		currency = frappe.db.get_value("Customer", row.party, "default_currency") or company_currency
		if currency == company_currency or row.party not in by_customer:
			continue
		sp = "zoho_repost"
		frappe.db.savepoint(sp)
		try:
			frappe.get_doc("Journal Entry", row.name).cancel()
			frappe.db.delete("GL Entry", {"voucher_type": "Journal Entry", "voucher_no": row.name})
			frappe.db.delete("Payment Ledger Entry", {"voucher_type": "Journal Entry", "voucher_no": row.name})
			frappe.delete_doc("Journal Entry", row.name, force=1, ignore_permissions=True)
			_ensure_opening_entry(row.party, by_customer[row.party], ctx)
			frappe.db.release_savepoint(sp)
			reposted += 1
		except Exception as exc:
			frappe.db.rollback(save_point=sp)
			errors.append({"name": row.party, "error": _error_text(exc)})
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return {"dry_run": dry_run, "reposted": reposted, "errors": errors[:20]}


def set_customer_receivable_accounts(dry_run=1):
	"""Sets each foreign-currency customer's receivable account (Accounts table, per company) to the receivable
	in the customer's billing currency, e.g. Debtors - USD for a USD customer."""
	dry_run = cint_bool(dry_run)
	company = frappe.db.get_value("Company", {}, "name")
	company_currency = frappe.get_cached_value("Company", company, "default_currency")
	updated, errors = 0, []
	customers = frappe.get_all("Customer", filters={"default_currency": ["not in", [company_currency, ""]]}, pluck="name")
	for name in customers:
		currency = frappe.db.get_value("Customer", name, "default_currency")
		sp = "zoho_party_acc"
		frappe.db.savepoint(sp)
		try:
			account = _receivable_for_currency(company, currency, company_currency)
			customer = frappe.get_doc("Customer", name)
			row = next((r for r in customer.accounts if r.company == company), None)
			if row and row.account == account:
				frappe.db.release_savepoint(sp)
				continue
			if row:
				row.account = account
			else:
				customer.append("accounts", {"company": company, "account": account})
			frappe.flags.zoho_import = True
			customer.save(ignore_permissions=True)
			frappe.db.release_savepoint(sp)
			updated += 1
		except Exception as exc:
			frappe.db.rollback(save_point=sp)
			errors.append({"name": name, "error": _error_text(exc)})
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return {"dry_run": dry_run, "updated": updated, "errors": errors[:20]}


def update_opening_entry_remarks(path, dry_run=1):
	"""Rewrites the remark of the opening entries already posted (same wording as new ones).
	Only the remark changes; the ledger is untouched."""
	dry_run = cint_bool(dry_run)
	company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value("Company", {}, "name")
	company_currency = frappe.get_cached_value("Company", company, "default_currency")
	by_customer = {}
	for record in read_rows(path):
		name = _customer_name(record)
		if name:
			by_customer[name] = record
	updated, missing = 0, []
	entries = frappe.db.sql(
		"""select je.name, jea.party from `tabJournal Entry` je join `tabJournal Entry Account` jea on jea.parent = je.name
		where je.is_opening = 'Yes' and je.docstatus = 1 and jea.party_type = 'Customer'""",
		as_dict=True,
	)
	for entry in entries:
		record = by_customer.get(entry.party)
		if not record:
			missing.append(entry.party)
			continue
		currency = frappe.db.get_value("Customer", entry.party, "default_currency") or company_currency
		amount = frappe.utils.flt(record.get("Opening Balance") or 0)
		rate = 1
		if currency != company_currency:
			rate = frappe.utils.flt(record.get("Opening Balance Exchange Rate") or 1) or 1
		remark = _opening_remark(entry.party, currency, amount, rate, flt(amount * rate, 2), company_currency)
		frappe.db.set_value("Journal Entry", entry.name, "user_remark", remark, update_modified=False)
		updated += 1
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return {"dry_run": dry_run, "updated": updated, "missing": missing[:20]}


def remove_opening_invoices(dry_run=1):
	"""Cancels and deletes the opening Sales Invoices the importer made earlier (the balance now lives in a Journal Entry)."""
	dry_run = cint_bool(dry_run)
	names = frappe.get_all("Sales Invoice", filters={"is_opening": "Yes", "remarks": "Opening balance imported from Zoho CRM", "docstatus": 1}, pluck="name")
	for name in names:
		frappe.get_doc("Sales Invoice", name).cancel()
		# The invoice and its cancellation net to zero; clear their ledger rows so the invoice can be deleted
		frappe.db.delete("Payment Ledger Entry", {"voucher_type": "Sales Invoice", "voucher_no": name})
		frappe.db.delete("GL Entry", {"voucher_type": "Sales Invoice", "voucher_no": name})
		frappe.delete_doc("Sales Invoice", name, force=1, ignore_permissions=True)
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return {"dry_run": dry_run, "removed": len(names)}


def import_customer(record, ctx):
	name = _customer_name(record)
	if not name:
		raise frappe.ValidationError(_("No Display Name, Company Name or person name on this row"))
	if frappe.db.exists("Customer", name):
		_ensure_opening_entry(name, record, ctx)
		return "skipped"
	customer = map_customer(record, ctx["territory"], ctx["industry"], ctx["customer_group"])
	mobile, email, notes = _contact_for_app(record)
	customer.mobile_no = mobile
	customer.email_id = email
	customer.insert(ignore_permissions=True)
	if notes:
		customer.add_comment("Comment", "Imported from Zoho CRM. " + "; ".join(notes))

	address = _billing_address(record, customer.name)
	if address:
		sp = "zoho_address"
		frappe.db.savepoint(sp)
		try:
			frappe.get_doc({"doctype": "Address", **address}).insert(ignore_permissions=True)
			frappe.db.release_savepoint(sp)
		except Exception as exc:
			frappe.db.rollback(save_point=sp)
			ctx["warnings"].append({"row": record["_row"], "name": name, "error": _("Address not saved: {0}").format(_error_text(exc))})
	_ensure_opening_entry(customer.name, record, ctx)
	return "created"


def add_missing_billing_addresses(path, dry_run=1):
	"""Adds the billing address to customers that were imported without one (the address was rejected
	on the first run). Only customers that exist and have no address linked are touched. dry_run=1 rolls back."""
	dry_run = cint_bool(dry_run)
	report = {"dry_run": dry_run, "added": 0, "skipped": 0, "failed": 0, "errors": []}
	ctx = {"warnings": []}
	for record in read_rows(path):
		name = _customer_name(record)
		if not name or not frappe.db.exists("Customer", name):
			report["skipped"] += 1
			continue
		if frappe.db.exists("Dynamic Link", {"link_doctype": "Customer", "link_name": name, "parenttype": "Address"}):
			report["skipped"] += 1
			continue
		address = _billing_address(record, name)
		if not address:
			report["skipped"] += 1
			continue
		sp = "zoho_addr_fix"
		frappe.db.savepoint(sp)
		try:
			frappe.get_doc({"doctype": "Address", **address}).insert(ignore_permissions=True)
			frappe.db.release_savepoint(sp)
			report["added"] += 1
		except Exception as exc:
			frappe.db.rollback(save_point=sp)
			report["failed"] += 1
			report["errors"].append({"row": record["_row"], "name": name, "error": _error_text(exc)})
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return report


# --------------------------------------------------------------------------- leads
def map_lead(record):
	lead = frappe.new_doc("Lead")
	_set(lead, "first_name", record.get("First Name"), required=False)
	_set(lead, "last_name", record.get("Last Name"), required=False)
	_set(lead, "company_name", record.get("Company"), required=False)
	email = clean(record.get("Email"))
	_set(lead, "email_id", email.lower() if email else None, required=False)
	_set(lead, "mobile_no", _mobile(mobile_of(record, LEAD_MOBILE_COLUMNS)), required=False)
	_set(lead, "source", _ensure_lead_source(record.get("Lead Source")), required=False)
	_set(lead, "lead_owner", _user_by_full_name(record.get("Lead Owner")), required=False)
	_add_note(lead, record)
	return lead


def import_lead(record, ctx):
	record_id = _record_id(record)
	if _already_imported("Lead", record_id):
		return "skipped"
	lead = map_lead(record)
	if not (lead.first_name or lead.last_name or lead.company_name):
		raise frappe.ValidationError(_("No name on this row"))
	# Mobile No, Email ID and Lead Source are not required on import (the Zoho export is missing some).
	# The form rules stay as they are; only this insert skips the mandatory check.
	# Email ID must be unique: a later lead with an email already used is imported without it, and
	# the note says which lead has that email, so nothing is lost.
	note = _record_note(record) or ""
	if lead.email_id:
		holder = frappe.db.get_value("Lead", {"email_id": lead.email_id}, "name")
		if holder:
			note = f"{note}. Email {lead.email_id} is already on lead {holder}".lstrip(". ")
			lead.email_id = None
	lead.set("notes", [])
	if note:
		lead.append("notes", {"note": note})
	lead.flags.ignore_mandatory = True
	lead.insert(ignore_permissions=True)
	return "created"


# --------------------------------------------------------------------------- deals
def map_deal(record, company, currency):
	deal = frappe.new_doc("Opportunity")
	_set(deal, "opportunity_from", "Customer")
	_set(deal, "opportunity_type", "Sales", required=False)
	_set(deal, "title", record.get("Deal Name"), required=False)
	_set(deal, "opportunity_amount", flt(record.get("Amount")), required=False)
	_set(deal, "currency", currency, required=False)
	_set(deal, "company", company)
	_set(deal, "transaction_date", getdate(record.get("Created Time") or nowdate()))
	_set(deal, "expected_closing", getdate(record["Closing Date"]) if clean(record.get("Closing Date")) else None, required=False)
	_set(deal, "opportunity_owner", _user_by_full_name(record.get("Deal Owner")), required=False)
	_add_note(deal, record)
	stage = STAGE_FROM_ZOHO.get(clean(record.get("Stage")) or "", DEFAULT_STAGE)
	_set(deal, "sales_stage", stage)
	return deal


def _customer_keys_from_file(path):
	"""Account name -> (mobile key, email key) from the Zoho customers file. Zoho lists some customers twice
	under different names; the app keeps one, so a deal for the other name is linked to that one."""
	from alantech_erp.sales.customer_unique import email_key, mobile_key

	keys = {}
	for record in read_rows(path):
		name = _customer_name(record)
		if not name:
			continue
		mobile = _mobile(mobile_of(record, ("MobilePhone", "Phone")))
		email = clean(record.get("EmailID"))
		keys[name] = (mobile_key(mobile) if mobile else None, email_key(email) if email else None)
	return keys


def _names_from_file(path):
	return sorted({_customer_name(r) for r in read_rows(path) if _customer_name(r)})


def _customer_for_account(account, ctx):
	customer = frappe.db.get_value("Customer", {"customer_name": account}, "name")
	if customer or not ctx.get("customer_keys") or account not in ctx["customer_keys"]:
		return customer
	mkey, ekey = ctx["customer_keys"][account]
	if mkey:
		customer = frappe.db.get_value("Customer", {"alt_mobile_key": mkey}, "name")
	if not customer and ekey:
		customer = frappe.db.get_value("Customer", {"alt_email_key": ekey}, "name")
	return customer


def _customer_for_deal(account, ctx):
	"""The customer for a deal's Account Name, so no deal is dropped:
	same name (letters in any case), the customer with the same mobile or email, a close spelling in the
	Zoho customers file, or else a new customer made from the account name. Returns (customer, note)."""
	customer = _customer_for_account(account, ctx)
	if customer:
		return customer, None if customer == account else f"Linked to existing customer {customer} (same mobile or email in Zoho)"

	found = frappe.db.sql("select name from `tabCustomer` where lower(customer_name) = lower(%s) limit 1", account)
	if found:
		return found[0][0], f"Linked to customer {found[0][0]} (same name, different letter case)"

	close = difflib.get_close_matches(account.lower(), [n.lower() for n in ctx.get("file_names") or []], n=1, cutoff=0.8)
	if close:
		match = next(n for n in ctx["file_names"] if n.lower() == close[0])
		customer = frappe.db.get_value("Customer", {"customer_name": match}, "name")
		if customer:
			return customer, f"Linked to {customer} (Zoho spells the account {account})"

	return _create_customer_for_deal(account, ctx), "Customer created from the deal: this account is not in the Zoho customers file"


def _create_customer_for_deal(account, ctx):
	customer = frappe.new_doc("Customer")
	_set(customer, "customer_name", account)
	_set(customer, "customer_type", "Company")
	_set(customer, "customer_group", ctx["customer_group"])
	_set(customer, "territory", ctx["territory"], required=False)
	_set(customer, "industry", ctx["industry"], required=False)
	customer.insert(ignore_permissions=True)
	customer.add_comment("Comment", "Imported from Zoho CRM: created from a deal's Account Name. This account is not in the Zoho customers file, so there is no mobile or email.")
	return customer.name


def import_deal(record, ctx):
	record_id = _record_id(record)
	if _already_imported("Opportunity", record_id):
		return "skipped"
	account = clean(record.get("Account Name"))
	if not account:
		raise frappe.ValidationError(_("No Account Name on this deal"))
	customer, how = _customer_for_deal(account, ctx)
	if how:
		ctx["warnings"].append({"row": record["_row"], "name": account, "error": how})
	deal = map_deal(record, ctx["company"], frappe.db.get_value("Customer", customer, "default_currency") or ctx["currency"])
	deal.party_name = customer
	deal.insert(ignore_permissions=True)
	return "created"



# --------------------------------------------------------------------------- master data
SALES_PERSON_ROOT = "Sales Team"
DEFAULT_INDUSTRY = "Other"


def create_master_data(files):
	"""Masters the Zoho rows point to, created before the imports (each one checked first, so re-runs are safe):
	  Lead Source   from the leads file (Lead Source column)
	  Sales Person  one per lead and deal owner, under "Sales Team" (owner names with no User stay as Sales Persons)
	  Sales Stage   every stage the deal mapping uses
	  Industry Type "Other"  for Company customers (Zoho has no industry)
	Owners that are not Users are listed, not created: a User needs an email the export does not have.
	Returns {"lead_sources", "sales_persons", "sales_stages", "owners_without_user", "errors"}.
	"""
	report = {"lead_sources": [], "sales_persons": [], "sales_stages": [], "owners_without_user": [], "errors": []}

	def ensure(doctype, key_field, value, extra=None):
		if frappe.db.exists(doctype, value):
			return False
		doc = {"doctype": doctype, key_field: value, **(extra or {})}
		try:
			frappe.get_doc(doc).insert(ignore_permissions=True)
			return True
		except Exception as exc:
			report["errors"].append({"master": doctype, "name": value, "error": _error_text(exc)})
			return False

	if files.get("leads"):
		for record in read_rows(files["leads"]):
			source = clean(record.get("Lead Source"))
			if source and ensure("Lead Source", "source_name", source):
				report["lead_sources"].append(source)

	owners = set()
	for kind in ("leads", "deals"):
		if not files.get(kind):
			continue
		column = "Lead Owner" if kind == "leads" else "Deal Owner"
		for record in read_rows(files[kind]):
			owner = clean(record.get(column))
			if owner:
				owners.add(owner)

	for owner in sorted(owners):
		if ensure("Sales Person", "sales_person_name", owner, {"parent_sales_person": SALES_PERSON_ROOT, "is_group": 0}):
			report["sales_persons"].append(owner)
		if not _user_by_full_name(owner):
			report["owners_without_user"].append(owner)

	# Zoho has no industry: every Company customer gets the "Other" Industry Type (required on a Company)
	if ensure("Industry Type", "industry", DEFAULT_INDUSTRY):
		report["industry_types"] = [DEFAULT_INDUSTRY]

	for stage in sorted(set(STAGE_FROM_ZOHO.values()) | {DEFAULT_STAGE}):
		if ensure("Sales Stage", "stage_name", stage):
			report["sales_stages"].append(stage)

	frappe.db.commit()
	return report

# --------------------------------------------------------------------------- runner
IMPORTERS = {"customers": import_customer, "leads": import_lead, "deals": import_deal}


def _context(territory, industry, customer_group, customers_path=None, kind=None):
	company = frappe.defaults.get_user_default("company") or frappe.db.get_single_value("Global Defaults", "default_company")
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
	return {
		"territory": territory,
		"industry": industry,
		"customer_group": customer_group or frappe.db.get_single_value("Selling Settings", "customer_group") or "Commercial",
		"company": company,
		"currency": currency,
		"warnings": [],
		"customer_keys": _customer_keys_from_file(customers_path) if kind == "deals" and customers_path else None,
		"file_names": _names_from_file(customers_path) if kind == "deals" and customers_path else [],
	}


def run(kind, path, dry_run=1, territory="All Territories", industry=None, customer_group=None, commit_every=50, customers_path=None):
	"""Import one Zoho export. dry_run=1 (default) rolls everything back and only reports.
	For deals, customers_path defaults to the customers file bundled with the app.

	Returns {"kind", "dry_run", "total", "created", "skipped", "failed", "errors", "warnings"}.
	"""
	if kind not in KINDS:
		frappe.throw(_("Kind must be one of {0}").format(", ".join(KINDS)))
	dry_run = cint_bool(dry_run)
	importer = IMPORTERS[kind]
	rows = read_rows(path)
	if kind == "deals" and not customers_path:
		customers_path = frappe.get_app_path("alantech_erp", "zoho_import", "customers.xlsx")
	ctx = _context(territory, industry or DEFAULT_INDUSTRY, customer_group, customers_path, kind)
	report = {"kind": kind, "dry_run": dry_run, "total": len(rows), "created": 0, "skipped": 0, "failed": 0, "errors": [], "warnings": []}

	frappe.flags.in_import = True
	frappe.flags.zoho_import = True
	try:
		for index, record in enumerate(rows, start=1):
			sp = "zoho_row"
			frappe.db.savepoint(sp)
			try:
				outcome = importer(record, ctx)
				frappe.db.release_savepoint(sp)
				report[outcome] += 1
			except Exception as exc:
				frappe.db.rollback(save_point=sp)
				report["failed"] += 1
				report["errors"].append({"row": record["_row"], "name": _row_label(record), "error": _error_text(exc)})
			finally:
				frappe.clear_messages()
			if not dry_run and index % commit_every == 0:
				frappe.db.commit()
	finally:
		frappe.flags.in_import = False
		frappe.flags.zoho_import = False

	report["warnings"] = ctx["warnings"]
	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	return report


def _row_label(record):
	return first_of(record, "Display Name", "Company Name", "Deal Name", "Last Name", "First Name", "Record Id") or ""


def cint_bool(value):
	return str(value).strip().lower() in ("1", "true", "yes")



# --------------------------------------------------------------------------- lead -> customer link
def link_leads_to_customers(dry_run=1):
	"""Link each lead to the customer it became (Lead.customer and Customer.lead_name), where the Zoho data shows it.
	Matched in this order: same email, same company name (Lead Company = Customer name, any letter case),
	same mobile number. A lead or customer that already has a link is left alone. dry_run=1 saves nothing."""
	from alantech_erp.sales.customer_unique import mobile_key

	dry_run = cint_bool(dry_run)
	leads = frappe.get_all(
		"Lead", filters={"customer": ["is", "not set"]},
		fields=["name", "email_id", "company_name", "mobile_no"],
	)
	by_email, by_name, by_mobile = {}, {}, {}
	for lead in leads:
		if lead.email_id:
			by_email.setdefault(lead.email_id.strip().lower(), lead.name)
		if lead.company_name:
			by_name.setdefault(lead.company_name.strip().lower(), lead.name)
		key = mobile_key(lead.mobile_no) if lead.mobile_no else None
		if key:
			by_mobile.setdefault(key, lead.name)

	report = {"dry_run": dry_run, "unlinked_leads": len(leads), "linked": 0, "by_email": 0, "by_name": 0, "by_mobile": 0, "links": []}
	used = set()
	customers = frappe.get_all("Customer", filters={"lead_name": ["is", "not set"]}, fields=["name", "customer_name", "email_id", "mobile_no"])
	for c in customers:
		lead, how = None, None
		if c.email_id and c.email_id.strip().lower() in by_email:
			lead, how = by_email[c.email_id.strip().lower()], "by_email"
		elif c.customer_name and c.customer_name.strip().lower() in by_name:
			lead, how = by_name[c.customer_name.strip().lower()], "by_name"
		elif c.mobile_no and mobile_key(c.mobile_no) in by_mobile:
			lead, how = by_mobile[mobile_key(c.mobile_no)], "by_mobile"
		if not lead or lead in used:
			continue
		used.add(lead)
		report[how] += 1
		report["linked"] += 1
		report["links"].append([c.name, lead, how])
		if not dry_run:
			frappe.db.set_value("Customer", c.name, "lead_name", lead, update_modified=False)
			frappe.db.set_value("Lead", lead, {"customer": c.name, "status": "Converted"}, update_modified=False)

	if dry_run:
		frappe.db.rollback()
	else:
		frappe.db.commit()
	report["links"] = report["links"][:20]
	return report


# --------------------------------------------------------------------------- audit (read only)
def _site_note_ids(doctype):
	"""Zoho Record Id -> site name, for Leads and Deals (the id is in their CRM Note)."""
	found = {}
	for row in frappe.get_all(
		"CRM Note", filters={"parenttype": doctype, "note": ["like", "%Zoho CRM record:%"]},
		fields=["parent", "note"], limit_page_length=0,
	):
		match = re.search(r"Zoho CRM record: (\S+)", row.note or "")
		if match:
			found[match.group(1)] = row.parent
	return found


def audit(out="/home/aadith/Downloads/zoho_site_audit.xlsx"):
	"""Read-only check of the site against the Zoho files: one row per Zoho record with its site status,
	the lead-to-customer links, and the deals' customers and stages. Writes an Excel workbook to `out`."""
	import collections

	import openpyxl
	from openpyxl.styles import Font

	base = frappe.get_app_path("alantech_erp", "zoho_import")
	wb = openpyxl.Workbook()
	wb.remove(wb.active)
	totals = collections.OrderedDict()

	def sheet(title, headers, rows):
		ws = wb.create_sheet(title)
		ws.append(headers)
		for cell in ws[1]:
			cell.font = Font(bold=True)
		for row in rows:
			ws.append(row)
		ws.freeze_panes = "A2"
		ws.auto_filter.ref = ws.dimensions

	# Leads
	lead_site = _site_note_ids("Lead")
	lead_rows, lead_counts = [], collections.Counter()
	for r in read_rows(base + "/leads.xlsx"):
		rid = _record_id(r)
		name = lead_site.get(rid)
		customer = frappe.db.get_value("Lead", name, "customer") if name else None
		link = ""
		if customer:
			cust = frappe.db.get_value("Customer", customer, ["customer_name", "email_id", "lead_name"], as_dict=True) or {}
			company = (clean(r.get("Company")) or "").lower()
			email = (clean(r.get("Email")) or "").lower()
			same = (cust.get("customer_name") or "").lower() == company or (email and (cust.get("email_id") or "").lower() == email)
			link = "OK" if same and cust.get("lead_name") == name else "Check"
		status = "On site" if name else "Missing"
		lead_counts[status] += 1
		if link == "Check":
			lead_counts["link check"] += 1
		lead_rows.append([r["_row"], rid, _row_label(r), status, name or "", customer or "", link])
	sheet("Leads", ["Zoho Row", "Record Id", "Name", "Status on site", "Site lead", "Linked customer", "Link check"], lead_rows)
	totals["Leads"] = (len(lead_rows), lead_counts["On site"], lead_counts["Missing"], lead_counts["link check"])

	# Customers
	site_cust = {c.customer_name: c.name for c in frappe.get_all("Customer", fields=["name", "customer_name"], limit_page_length=0)}
	kept = set(frappe.get_all(
		"Comment", filters={"reference_doctype": "Customer", "content": ["like", "%Imported from Zoho CRM%"]},
		pluck="reference_name", limit_page_length=0,
	))
	cust_rows, cust_counts = [], collections.Counter()
	for r in read_rows(base + "/customers.xlsx"):
		nm = _customer_name(r)
		name = site_cust.get(nm)
		status = "On site" if name else "Missing"
		cust_counts[status] += 1
		cust_rows.append([r["_row"], nm or "", status, name or "", "Yes" if name in kept else ""])
	sheet("Customers", ["Zoho Row", "Customer name", "Status on site", "Site customer", "Values kept as comment"], cust_rows)
	no_industry = len(frappe.get_all("Customer", filters={"customer_type": "Company", "industry": ["is", "not set"]}, limit_page_length=0))
	totals["Customers"] = (len(cust_rows), cust_counts["On site"], cust_counts["Missing"], no_industry)

	# Deals
	opp_site = _site_note_ids("Opportunity")
	deal_rows, deal_counts = [], collections.Counter()
	for r in read_rows(base + "/deals.xlsx"):
		rid = _record_id(r)
		opp = opp_site.get(rid)
		if not opp:
			status, detail = "Missing", ""
		else:
			o = frappe.db.get_value("Opportunity", opp, ["party_name", "sales_stage", "opportunity_amount"], as_dict=True)
			expected = STAGE_FROM_ZOHO.get(clean(r.get("Stage")) or "", DEFAULT_STAGE)
			problems = []
			if o.sales_stage != expected:
				problems.append(f"stage is {o.sales_stage}, expected {expected}")
			if abs(flt(o.opportunity_amount) - flt(r.get("Amount"))) > 0.5:
				problems.append(f"amount {o.opportunity_amount} differs from Zoho {flt(r.get('Amount'))}")
			account = clean(r.get("Account Name"))
			if account and o.party_name != account:
				problems.append(f"customer {o.party_name} (Zoho account: {account})")
			status = "On site - check" if problems else "On site"
			detail = "; ".join(problems)
		deal_counts[status] += 1
		deal_rows.append([r["_row"], rid, clean(r.get("Deal Name")) or "", clean(r.get("Account Name")) or "", status, opp or "", detail])
	sheet("Deals", ["Zoho Row", "Record Id", "Deal Name", "Zoho account", "Status on site", "Site deal", "Problems"], deal_rows)
	totals["Deals"] = (len(deal_rows), deal_counts["On site"] + deal_counts["On site - check"], deal_counts["Missing"], deal_counts["On site - check"])

	summary = wb.create_sheet("Summary", 0)
	summary.append(["Sheet", "Zoho rows", "On site", "Missing", "Needs a check"])
	for cell in summary[1]:
		cell.font = Font(bold=True)
	for name, (total, on_site, missing, check) in totals.items():
		summary.append([name, total, on_site, missing, check])
	summary.append([])
	summary.append(["Customers: companies with no Industry", no_industry])
	summary.append(["Leads: links to check (Link check = Check)", lead_counts["link check"]])
	summary.append(["Deals: rows to check (Problems column)", deal_counts["On site - check"]])
	summary.column_dimensions["A"].width = 44
	wb.save(out)
	return {"workbook": out, "totals": {k: list(v) for k, v in totals.items()}, "companies_without_industry": no_industry}
