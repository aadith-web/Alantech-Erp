"""Customer overview: Net Sales / Receivable / Overdue in the customer's billing currency
(Customer > Billing Currency), shown on the Customer form cards.

Each transaction is converted on its own:
- an invoice in the billing currency uses its own amounts, so the exchange rate typed on that
  transaction is already in them (base amount = amount x its conversion rate);
- any other invoice uses its company-currency amount, converted at the ERPNext Currency Exchange
  rate for the invoice's posting date (the only rate there is for those invoices).

Returns None when the billing currency is the company currency or the user cannot see accounts.
Returns {"available": False} when an invoice needs a Currency Exchange rate that is missing."""

import frappe
from frappe.utils import flt, getdate, today

from erpnext.selling.doctype.customer.customer_overview import (
	accounts_access,
	check_access,
	invoice_filters,
	resolve_period,
)
from erpnext.setup.utils import get_exchange_rate

FIELDS = [
	"name",
	"currency",
	"posting_date",
	"due_date",
	"net_total",
	"base_net_total",
	"outstanding_amount",
	"base_outstanding_amount",
]


class MissingRate(Exception):
	pass


@frappe.whitelist()
def get_billing_overview(customer: str, company: str, period: str = "Current Fiscal Year"):
	check_access(customer, company)
	if not accounts_access():
		return None

	billing = frappe.db.get_value("Customer", customer, "default_currency")
	company_currency = frappe.get_cached_value("Company", company, "default_currency")
	if not billing or billing == company_currency:
		return None

	as_of = getdate(today())
	from_date, to_date = resolve_period(period, company, as_of)
	rates = {}

	def to_billing(doc, amount, base_amount):
		if doc.currency == billing:
			return flt(amount)
		key = str(doc.posting_date)
		if key not in rates:
			rates[key] = flt(get_exchange_rate(company_currency, billing, doc.posting_date))
		if not rates[key]:
			raise MissingRate(key)
		return flt(base_amount) * rates[key]

	try:
		net_sales = sum(
			to_billing(doc, doc.net_total, doc.base_net_total)
			for doc in frappe.get_list(
				"Sales Invoice",
				filters=invoice_filters(customer, company, from_date, to_date),
				fields=FIELDS,
				limit=0,
			)
		)
		# all open invoices, opening balances included (as the company receivable), returns net off
		open_invoices = frappe.get_list(
			"Sales Invoice",
			filters={
				"docstatus": 1,
				"customer": customer,
				"company": company,
				"outstanding_amount": ["!=", 0],
			},
			fields=FIELDS,
			limit=0,
		)
		receivable = 0.0
		overdue = 0.0
		for doc in open_invoices:
			amount = to_billing(doc, doc.outstanding_amount, doc.base_outstanding_amount)
			receivable += amount
			if flt(doc.outstanding_amount) > 0 and doc.due_date and getdate(doc.due_date) < as_of:
				overdue += amount
	except MissingRate:
		return {"currency": billing, "available": False}

	return {
		"currency": billing,
		"available": True,
		"net_sales": flt(net_sales),
		"receivable": flt(receivable),
		"overdue": flt(overdue),
	}
