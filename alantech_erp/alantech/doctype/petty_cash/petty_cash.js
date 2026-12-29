// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Petty Cash", {
    onload(frm) {
        frm.set_df_property("petty_cash_account", "read_only", 1);
        frm.set_df_property("account", "read_only", 1);

        if (frm.is_new()) {
            frm.trigger("set_petty_cash_account");
            frm.trigger("set_payment_account");
        }
    },

    company(frm) {
        frm.trigger("set_petty_cash_account");
        frm.trigger("set_payment_account");
    },

    mode_of_payment(frm) {
        frm.trigger("set_payment_account");
    },

    async set_petty_cash_account(frm) {
        if (!frm.doc.company) {
            frm.set_value("petty_cash_account", "");
            return;
        }

        const company = frm.doc.company;

        const { message } = await frappe.db.get_value(
            "Account",
            {
                account_name: "Petty Cash",
                company: company,
                account_type: "Cash",
                is_group: 0
            },
            "name"
        );

        if (frm.doc.company === company) {
            frm.set_value(
                "petty_cash_account",
                message?.name || ""
            );
        }
    },

    async set_payment_account(frm) {
        await frm.set_value("account", "");

        if (!frm.doc.mode_of_payment || !frm.doc.company) {
            return;
        }

        const company = frm.doc.company;
        const mode_of_payment = frm.doc.mode_of_payment;

        const { message } = await frappe.call({
            method: "alantech_erp.alantech.doctype.petty_cash.petty_cash.get_payment_account",
            args: {
                mode_of_payment: mode_of_payment,
                company: company
            }
        });

        if (
            frm.doc.company === company &&
            frm.doc.mode_of_payment === mode_of_payment
        ) {
            frm.set_value("account", message || "");
        }
    }
});