import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PettyCashExpense(Document):

    def validate(self):

        self.set_petty_cash_account()

        self.set_petty_cash_balance()

        self.validate_expense_details()

        self.calculate_totals()

        self.validate_petty_cash_balance()

    # Create or update Draft Journal Entry on Save

    def on_update(self):

        if self.docstatus == 0:

            self.create_journal_entry()

    # Submit corresponding Journal Entry

    def on_submit(self):

        journal_entry_name = self.create_journal_entry()

        journal_entry = frappe.get_doc(
            "Journal Entry",
            journal_entry_name
        )

        if journal_entry.docstatus == 0:

            journal_entry.submit()

    # Set Petty Cash Account

    def set_petty_cash_account(self):

        self.petty_cash_account = get_petty_cash_account(
            self.company
        )

    # Fetch actual available balance

    def set_petty_cash_balance(self):

        self.petty_cash_balance = get_petty_cash_balance(
            self.company,
            self.location,
            self.petty_cash_account,
            self.posting_date
        )

    # Validate Expense Details

    def validate_expense_details(self):

        if not self.petty_cash_expense_detail:

            frappe.throw(
                _("Please add at least one Expense Detail")
            )

        for row in self.petty_cash_expense_detail:

            if not row.expense_type:

                frappe.throw(
                    _("Row {0}: Expense Type is required").format(
                        row.idx
                    )
                )

            if flt(row.amount) <= 0:

                frappe.throw(
                    _("Row {0}: Amount must be greater than zero").format(
                        row.idx
                    )
                )

            row.expense_account = get_expense_account(
                row.expense_type,
                self.company
            )

    # Calculate Total Expense and Remaining Balance

    def calculate_totals(self):

        self.total_expense_amount = flt(
            sum(
                flt(row.amount)
                for row in self.petty_cash_expense_detail
            ),
            self.precision("total_expense_amount")
        )

        self.remaining_balance = flt(
            flt(self.petty_cash_balance)
            - flt(self.total_expense_amount),
            self.precision("remaining_balance")
        )

    # Validate available Petty Cash Balance

    def validate_petty_cash_balance(self):
        available_balance = flt(self.petty_cash_balance)
        total_expense = flt(self.total_expense_amount)

        if total_expense > available_balance:
            shortage_amount = total_expense - available_balance

            frappe.throw(
                _(
                    "Insufficient Petty Cash Balance.<br><br>"
                    "Available Balance: ₹{0:,.2f}<br>"
                    "Requested Amount: ₹{1:,.2f}<br>"
                    "Shortage Amount: ₹{2:,.2f}<br><br>"
                    "Expense amount cannot exceed the available petty cash balance."
                ).format(
                    available_balance,
                    total_expense,
                    shortage_amount
                ),
                title=_("Insufficient Petty Cash Balance")
            )

    # Fetch existing Journal Entry

    def get_linked_journal_entry(self):

        journal_entries = frappe.get_all(
            "Journal Entry",
            filters={
                "custom_petty_cash_expense_reference": self.name,
                "docstatus": ["!=", 2]
            },
            pluck="name"
        )

        if len(journal_entries) > 1:

            frappe.throw(
                _("Multiple Journal Entries found for {0}").format(
                    self.name
                )
            )

        if journal_entries:

            return journal_entries[0]

        return None

    # Create or Update Draft Journal Entry

    def create_journal_entry(self):

        journal_entry_name = self.get_linked_journal_entry()

        if journal_entry_name:

            journal_entry = frappe.get_doc(
                "Journal Entry",
                journal_entry_name
            )

            if journal_entry.docstatus != 0:

                frappe.throw(
                    _("Journal Entry is not in Draft status")
                )

        else:

            journal_entry = frappe.new_doc(
                "Journal Entry"
            )

        # Set Journal Entry header details

        journal_entry.voucher_type = "Journal Entry"

        journal_entry.company = self.company

        journal_entry.posting_date = self.posting_date

        journal_entry.custom_petty_cash_expense_reference = (
            self.name
        )

        journal_entry.user_remark = (
            f"Petty Cash Expense against {self.name}"
        )

        # Set Location in header if the field exists

        if journal_entry.meta.has_field("location"):

            journal_entry.location = self.location

        # Fetch Company's default Cost Center

        cost_center = frappe.db.get_value(
            "Company",
            self.company,
            "cost_center"
        )

        # Clear existing account rows

        journal_entry.set("accounts", [])

        # Debit Expense Accounts

        for row in self.petty_cash_expense_detail:

            journal_entry.append("accounts", {

                "account": row.expense_account,

                "debit_in_account_currency": flt(
                    row.amount
                ),

                "credit_in_account_currency": 0,

                "location": self.location,

                "cost_center": cost_center,

                "user_remark": row.get("description")

            })

        # Credit Petty Cash Account

        journal_entry.append("accounts", {

            "account": self.petty_cash_account,

            "debit_in_account_currency": 0,

            "credit_in_account_currency": flt(
                self.total_expense_amount
            ),

            "location": self.location,

            "cost_center": cost_center

        })

        # Save Journal Entry as Draft

        journal_entry.save()

        return journal_entry.name


# Fetch Company's Petty Cash Account

@frappe.whitelist()
def get_petty_cash_account(company):

    frappe.has_permission(
        "Petty Cash Expense",
        "read",
        throw=True
    )

    if not company:

        frappe.throw(
            _("Company is required")
        )

    accounts = frappe.get_all(
        "Account",
        filters={
            "company": company,
            "account_name": "Petty Cash",
            "account_type": "Cash",
            "is_group": 0,
            "disabled": 0
        },
        pluck="name",
        limit_page_length=2
    )

    if not accounts:

        frappe.throw(
            _("Petty Cash Account not found for Company {0}").format(
                company
            )
        )

    if len(accounts) > 1:

        frappe.throw(
            _("Multiple Petty Cash Accounts found for Company {0}").format(
                company
            )
        )

    return accounts[0]


# Fetch Cumulative Location-wise Petty Cash Balance

@frappe.whitelist()
def get_petty_cash_balance(
    company,
    location,
    petty_cash_account,
    posting_date
):

    frappe.has_permission(
        "Petty Cash Expense",
        "read",
        throw=True
    )

    if not all([
        company,
        location,
        petty_cash_account,
        posting_date
    ]):
        return 0

    account = frappe.db.get_value(
        "Account",
        petty_cash_account,
        [
            "company",
            "account_name",
            "account_type",
            "is_group",
            "disabled"
        ],
        as_dict=True
    )

    if (
        not account
        or account.company != company
        or account.account_name != "Petty Cash"
        or account.account_type != "Cash"
        or account.is_group
        or account.disabled
    ):

        frappe.throw(
            _("Invalid Petty Cash Account")
        )

    balance = frappe.db.sql("""
        SELECT
            COALESCE(SUM(debit), 0) AS total_debit,
            COALESCE(SUM(credit), 0) AS total_credit
        FROM `tabGL Entry`
        WHERE company = %s
            AND account = %s
            AND location = %s
            AND posting_date <= %s
            AND is_cancelled = 0
    """, (
        company,
        petty_cash_account,
        location,
        posting_date
    ), as_dict=True)

    total_debit = flt(balance[0].total_debit)

    total_credit = flt(balance[0].total_credit)

    available_balance = total_debit - total_credit

    return available_balance


# Fetch Expense Account

@frappe.whitelist()
def get_expense_account(expense_type, company):

    frappe.has_permission(
        "Petty Cash Expense",
        "read",
        throw=True
    )

    if not expense_type or not company:

        frappe.throw(
            _("Expense Type and Company are required")
        )

    expense_account = frappe.db.get_value(
        "Expense Claim Account",
        {
            "parent": expense_type,
            "parenttype": "Expense Claim Type",
            "parentfield": "accounts",
            "company": company
        },
        "default_account"
    )

    if not expense_account:

        frappe.throw(
            _(
                "Default Expense Account is not configured "
                "for Expense Type {0} in Company {1}."
            ).format(
                expense_type,
                company
            )
        )

    account = frappe.db.get_value(
        "Account",
        expense_account,
        [
            "company",
            "root_type",
            "is_group",
            "disabled"
        ],
        as_dict=True
    )

    if (
        not account
        or account.company != company
        or account.root_type != "Expense"
        or account.is_group
        or account.disabled
    ):

        frappe.throw(
            _("Invalid Expense Account {0} for Company {1}.").format(
                expense_account,
                company
            )
        )

    return expense_account