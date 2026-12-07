# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Training cost charged to cost centers when a Training Event is completed (ClickUp 14yr2e58rxc,
parent 14yr2e58rx1).

Training Event > Training Cost (custom fields, editable after submit until charged):
    Cost          the event's total cost
    Cost Center   optional: everything goes to it ("a budget per course"); empty: the cost is split
                  equally over the attendees (Attendance not Absent), each share by the employee's
                  cost centers: the Cost Centers % of their latest submitted Salary Structure
                  Assignment (as HRMS payroll does), else the employee's / department's Payroll Cost
                  Center, else the company's default cost center
    Journal Entry, Charged To: set when charged (read only)
Company > Training Expense Account / Training Cost Center (central, credited).

When a submitted event's Status becomes Completed with a Cost, a submitted Journal Entry moves the cost
from the central training cost center to the attendees' (or the event's) cost centers, on the
Training Expense Account, dated the event's end:
    Dr Training Expense Account   per cost center (cost center of the attendee / event)
    Cr Training Expense Account   Training Cost Center (central, where the training invoices are booked)
Status changed back from Completed, or the event cancelled: the Journal Entry is cancelled. Cost /
Cost Center cannot change while charged.
execute (after_migrate, create-only): the custom fields; per company a "Training Expenses" account under
Indirect Expenses and the default cost center as Training Cost Center when not set.
The split basis waits for the confirm task (14yr2e58rxd); both bases are supported per event.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt, getdate

DOCTYPE = "Training Event"
COST, COST_CENTER, JOURNAL, SPLIT = "alt_training_cost", "alt_cost_center", "alt_journal_entry", "alt_cost_split"
EXPENSE_ACCOUNT, CENTRAL_CC = "alt_training_expense_account", "alt_training_cost_center"
ACCOUNT_NAME = "Training Expenses"

CUSTOM_FIELDS = {
	DOCTYPE: [
		{"fieldname": "alt_cost_section", "label": "Training Cost", "fieldtype": "Section Break", "insert_after": "end_time"},
		{"fieldname": COST, "label": "Cost", "fieldtype": "Currency", "allow_on_submit": 1, "non_negative": 1,
		 "insert_after": "alt_cost_section",
		 "description": "Charged to the cost centers when the event's Status becomes Completed"},
		{"fieldname": COST_CENTER, "label": "Cost Center", "fieldtype": "Link", "options": "Cost Center", "allow_on_submit": 1,
		 "insert_after": COST,
		 "description": "Charge everything to this cost center; empty: split equally over the attendees, by each employee's cost centers"},
		{"fieldname": "alt_cost_column", "fieldtype": "Column Break", "insert_after": COST_CENTER},
		{"fieldname": JOURNAL, "label": "Journal Entry", "fieldtype": "Link", "options": "Journal Entry", "read_only": 1,
		 "no_copy": 1, "allow_on_submit": 1, "insert_after": "alt_cost_column"},
		{"fieldname": SPLIT, "label": "Charged To", "fieldtype": "Small Text", "read_only": 1, "no_copy": 1,
		 "allow_on_submit": 1, "insert_after": JOURNAL},
	],
	"Company": [
		{"fieldname": EXPENSE_ACCOUNT, "label": "Training Expense Account", "fieldtype": "Link", "options": "Account",
		 "insert_after": "default_payroll_payable_account",
		 "description": "Completed training events are charged to cost centers on this account"},
		{"fieldname": CENTRAL_CC, "label": "Training Cost Center", "fieldtype": "Link", "options": "Cost Center",
		 "insert_after": EXPENSE_ACCOUNT,
		 "description": "Where training invoices are booked; credited when the cost is charged to the attendees' cost centers"},
	],
}


class TrainingCostError(frappe.ValidationError):
	pass


def throw(message, title=None):
	frappe.throw(message, TrainingCostError, title=title or _("Training Cost"))


def execute():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	for company in frappe.get_all("Company", fields=["name", "abbr", "cost_center"]):
		values = frappe.db.get_value("Company", company.name, [EXPENSE_ACCOUNT, CENTRAL_CC], as_dict=True)
		if not values.get(EXPENSE_ACCOUNT):
			account = training_account(company)
			if account:
				frappe.db.set_value("Company", company.name, EXPENSE_ACCOUNT, account)
		if not values.get(CENTRAL_CC) and company.cost_center:
			frappe.db.set_value("Company", company.name, CENTRAL_CC, company.cost_center)


def training_account(company):
	name = f"{ACCOUNT_NAME} - {company.abbr}"
	if frappe.db.exists("Account", name):
		return name
	parent = frappe.db.get_value(
		"Account", {"company": company.name, "account_name": "Indirect Expenses", "is_group": 1}, "name"
	) or frappe.db.get_value("Account", {"company": company.name, "root_type": "Expense", "is_group": 1}, "name",
		order_by="lft asc")
	if not parent:
		return None
	return frappe.get_doc({
		"doctype": "Account", "account_name": ACCOUNT_NAME, "parent_account": parent, "company": company.name,
		"root_type": "Expense", "report_type": "Profit and Loss", "account_type": "Expense Account",
	}).insert(ignore_permissions=True).name


# --- cost centers ---------------------------------------------------------------------------------


def employee_cost_centers(employee, on_date):
	"""{cost center: %} of the employee on the date."""
	assignment = frappe.get_all(
		"Salary Structure Assignment",
		filters={"employee": employee, "docstatus": 1, "from_date": ("<=", getdate(on_date))},
		pluck="name", order_by="from_date desc", limit=1,
	)
	if assignment:
		rows = frappe.get_all("Employee Cost Center", filters={"parent": assignment[0], "parenttype": "Salary Structure Assignment"},
			fields=["cost_center", "percentage"])
		if rows:
			return {r.cost_center: flt(r.percentage) for r in rows}
	values = frappe.db.get_value("Employee", employee, ["payroll_cost_center", "department", "company"], as_dict=True)
	cost_center = values.payroll_cost_center or (
		values.department and frappe.db.get_value("Department", values.department, "payroll_cost_center")
	) or frappe.db.get_value("Company", values.company, "cost_center")
	return {cost_center: 100.0}


def allocation(doc):
	"""[(cost center, amount)], amounts adding up to the cost."""
	cost = flt(doc.get(COST), 2)
	if doc.get(COST_CENTER):
		return [(doc.get(COST_CENTER), cost)]
	attendees = [r.employee for r in doc.employees if r.employee and r.attendance != "Absent"]
	if not attendees:
		throw(_("Training Event {0} has no attendees to charge its cost to: add them, or set its Cost Center.").format(
			frappe.bold(doc.name)
		))
	on_date = getdate(doc.end_time or doc.start_time)
	totals = {}
	share = cost / len(attendees)
	for employee in attendees:
		for cost_center, percent in employee_cost_centers(employee, on_date).items():
			totals[cost_center] = totals.get(cost_center, 0) + share * percent / 100
	lines = [[cc, flt(amount, 2)] for cc, amount in sorted(totals.items())]
	lines[-1][1] = flt(lines[-1][1] + cost - sum(a for _cc, a in lines), 2)  # rounding
	return [tuple(line) for line in lines]


# --- posting --------------------------------------------------------------------------------------


def active_journal(doc):
	name = doc.get(JOURNAL)
	return name if name and frappe.db.get_value("Journal Entry", name, "docstatus") == 1 else None


def validate(doc, method=None):
	"""Training Event validate: cost center of the event's company."""
	if doc.get(COST_CENTER) and doc.company:
		cc_company = frappe.db.get_value("Cost Center", doc.get(COST_CENTER), "company")
		if cc_company != doc.company:
			throw(_("Cost Center {0} belongs to {1}, not {2}.").format(frappe.bold(doc.get(COST_CENTER)), cc_company, doc.company))


def before_update_after_submit(doc, method=None):
	before = doc.get_doc_before_save()
	if before and active_journal(before) and (
		flt(doc.get(COST)) != flt(before.get(COST)) or (doc.get(COST_CENTER) or None) != (before.get(COST_CENTER) or None)
	):
		throw(_("The cost is already charged ({0}): set the Status back from Completed first.").format(before.get(JOURNAL)),
			_("Already Charged"))
	validate(doc)


def sync(doc, method=None):
	"""Training Event on_submit / on_update_after_submit / on_cancel: post or cancel the Journal Entry."""
	due = doc.docstatus == 1 and doc.event_status == "Completed" and flt(doc.get(COST)) > 0
	posted = active_journal(doc)
	if due and not posted:
		post(doc)
	elif not due and posted:
		journal = frappe.get_doc("Journal Entry", posted)
		journal.flags.ignore_permissions = True
		journal.flags.ignore_links = True  # the event's own link to it, cleared just below
		journal.cancel()
		doc.db_set({JOURNAL: None, SPLIT: None}, update_modified=False)


def post(doc):
	if not doc.company:
		throw(_("Set the Company on training event {0} before completing it.").format(frappe.bold(doc.name)))
	account, central = frappe.db.get_value("Company", doc.company, [EXPENSE_ACCOUNT, CENTRAL_CC])
	central = central or frappe.db.get_value("Company", doc.company, "cost_center")
	if not account:
		throw(_("Set the Training Expense Account on company {0}.").format(frappe.bold(doc.company)))
	lines = allocation(doc)
	cost = flt(doc.get(COST), 2)
	journal = frappe.get_doc({
		"doctype": "Journal Entry",
		"voucher_type": "Journal Entry",
		"company": doc.company,
		"posting_date": getdate(doc.end_time or doc.start_time),
		"user_remark": _("Cost of training event {0} charged to cost centers").format(doc.name),
		"accounts": [
			*({"account": account, "cost_center": cc, "debit_in_account_currency": amount} for cc, amount in lines),
			{"account": account, "cost_center": central, "credit_in_account_currency": cost},
		],
	})
	journal.flags.ignore_permissions = True
	journal.insert()
	journal.submit()
	journal.add_comment("Comment", _("Training cost of {0}").format(frappe.utils.get_link_to_form(DOCTYPE, doc.name)))
	split = "\n".join(f"{cc}: {frappe.format(amount, {'fieldtype': 'Currency'})}" for cc, amount in lines)
	doc.db_set({JOURNAL: journal.name, SPLIT: split}, update_modified=False)
