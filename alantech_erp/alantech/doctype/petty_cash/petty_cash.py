
# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class PettyCash(Document):

    def validate(self):
        self.account = get_payment_account(
            self.mode_of_payment,
            self.company
        )

        if flt(self.amount) <= 0:
            frappe.throw(
                _("Amount must be greater than zero")
            )

        if not self.petty_cash_account:
            frappe.throw(
                _("Petty Cash Account is required")
            )

        if self.petty_cash_account == self.account:
            frappe.throw(
                _("Debit and Credit accounts cannot be the same")
            )

    def on_update(self):
        if self.docstatus == 0:
            self.create_journal_entry()

    def on_submit(self):

        journal_entry_name = self.get_journal_entry()

        if not journal_entry_name:
            frappe.throw(
                _("Journal Entry is not created")
            )

        journal_entry = frappe.get_doc(
            "Journal Entry",
            journal_entry_name
        )

        if journal_entry.docstatus == 0:
            journal_entry.submit()

        self.db_set(
            "journal_entry",
            journal_entry.name
        )

    def on_cancel(self):

        journal_entry_name = self.get_journal_entry()

        if journal_entry_name:

            journal_entry = frappe.get_doc(
                "Journal Entry",
                journal_entry_name
            )

            if journal_entry.docstatus == 1:
                journal_entry.cancel()

    def get_journal_entry(self):

        journal_entries = frappe.get_all(
            "Journal Entry",
            filters={
                "custom_petty_cash_reference": self.name,
                "docstatus": ["!=", 2]
            },
            pluck="name"
        )

        if len(journal_entries) > 1:
            frappe.throw(
                _("Multiple Journal Entries found against {0}").format(
                    self.name
                )
            )

        return journal_entries[0] if journal_entries else None

    def create_journal_entry(self):

        journal_entry_name = self.get_journal_entry()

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
            journal_entry = frappe.new_doc("Journal Entry")

        journal_entry.voucher_type = "Petty Cash Issue"
        journal_entry.company = self.company
        journal_entry.posting_date = self.posting_date
        journal_entry.custom_petty_cash_reference = self.name

        journal_entry.user_remark = (
            f"Petty Cash Issue against {self.name}"
        )

        journal_entry.set("accounts", [])

        # Debit Account
        journal_entry.append("accounts", {
            "account": self.petty_cash_account,
            "debit_in_account_currency": flt(self.amount),
            "credit_in_account_currency": 0,
            "location": self.location
        })

        # Credit Account
        journal_entry.append("accounts", {
            "account": self.account,
            "debit_in_account_currency": 0,
            "credit_in_account_currency": flt(self.amount)
        })

        journal_entry.save()

        if self.get("journal_entry") != journal_entry.name:
            self.db_set(
                "journal_entry",
                journal_entry.name
            )


@frappe.whitelist()
def get_payment_account(mode_of_payment, company):

    account = frappe.db.get_value(
        "Mode of Payment Account",
        {
            "parent": mode_of_payment,
            "parenttype": "Mode of Payment",
            "company": company
        },
        "default_account"
    )

    if not account:
        frappe.throw(_("Account does not exist"))

    if not frappe.db.exists("Account", account):
        frappe.throw(_("Account does not exist"))

    return account
