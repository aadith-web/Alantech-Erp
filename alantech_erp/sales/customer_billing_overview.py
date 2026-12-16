"""Customer overview: Net Sales / Receivable / Overdue in the customer's billing currency
(Customer > Billing Currency), shown on the Customer form cards.

The figures are the company-currency amounts from the overview, converted at the exchange rate
for the as-of date (ERPNext Currency Exchange, or the rate on the posted invoices / journal
entries). They are estimates, so the card marks them with "≈". Returns None when the billing
currency is the company currency, the user cannot see accounts, or no rate is available."""

import frappe
from frappe.utils import flt, getdate, today

from erpnext.selling.doctype.customer.customer_overview import (
	accounts_access,
	check_access,
	receivables,
	resolve_period,
	sales_totals,
)
from erpnext.setup.utils import get_exchange_rate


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

	try:
		rate = flt(get_exchange_rate(company_currency, billing, as_of))
	except Exception:
		rate = 0
	if not rate:
		return {"currency": billing, "rate": None}

	net_sales = sales_totals(customer, company, from_date, to_date)[0]
	ar = receivables(customer, company, as_of)

	return {
		"currency": billing,
		"rate": rate,
		"net_sales": flt(net_sales * rate),
		"receivable": flt(ar["outstanding"] * rate),
		"overdue": flt(ar["overdue"] * rate),
	}
