
const PETTY_CASH_METHOD =
    "alantech_erp.alantech.doctype.petty_cash_expense.petty_cash_expense";

frappe.ui.form.on("Petty Cash Expense", {

    async onload(frm) {

        [
            "petty_cash_account",
            "petty_cash_balance",
            "total_expense_amount",
            "remaining_balance"
        ].forEach(fieldname => {

            frm.set_df_property(
                fieldname,
                "read_only",
                1
            );
        });

        if (frm.is_new()) {
            await frm.trigger("set_petty_cash_account");
        }
    },

    async company(frm) {

        for (const row of
            frm.doc.petty_cash_expense_detail || []) {

            await frappe.model.set_value(
                row.doctype,
                row.name,
                "expense_account",
                ""
            );
        }

        await frm.trigger("set_petty_cash_account");

        for (const row of
            frm.doc.petty_cash_expense_detail || []) {

            if (row.expense_type && frm.doc.company) {

                await frm.script_manager.trigger(
                    "expense_type",
                    row.doctype,
                    row.name
                );
            }
        }
    },

    location(frm) {
        return frm.trigger("set_petty_cash_account");
    },

    posting_date(frm) {
        return frm.trigger("get_petty_cash_balance");
    },

    petty_cash_balance(frm) {
        return frm.trigger("calculate_totals");
    },

    // Fetch Company's Petty Cash Account

    async set_petty_cash_account(frm) {

        await frm.set_value("petty_cash_account", "");
        await frm.set_value("petty_cash_balance", 0);

        if (!frm.doc.company || !frm.doc.location) {
            return;
        }

        const company = frm.doc.company;
        const location = frm.doc.location;

        const result = await frappe.call({

            method:
                PETTY_CASH_METHOD + ".get_petty_cash_account",

            args: {
                company: company
            }
        });

        if (
            frm.doc.company !== company ||
            frm.doc.location !== location
        ) {
            return;
        }

        if (result.message) {

            await frm.set_value(
                "petty_cash_account",
                result.message
            );

            await frm.trigger("get_petty_cash_balance");
        }
    },

    // Fetch cumulative location-wise balance

    async get_petty_cash_balance(frm) {

        if (frm.doc.docstatus !== 0) {
            return;
        }

        if (
            !frm.doc.company ||
            !frm.doc.location ||
            !frm.doc.petty_cash_account ||
            !frm.doc.posting_date
        ) {

            await frm.set_value(
                "petty_cash_balance",
                0
            );

            return;
        }

        const args = {

            company: frm.doc.company,

            location: frm.doc.location,

            petty_cash_account:
                frm.doc.petty_cash_account,

            posting_date: frm.doc.posting_date
        };

        const result = await frappe.call({

            method:
                PETTY_CASH_METHOD + ".get_petty_cash_balance",

            args: args
        });

        if (Object.keys(args).some(
            key => frm.doc[key] !== args[key]
        )) {
            return;
        }

        await frm.set_value(
            "petty_cash_balance",
            flt(result.message)
        );

        await frm.trigger("calculate_totals");
    },

    // Calculate Total Expense and Remaining Balance

    async calculate_totals(frm) {

        let total = 0;

        (frm.doc.petty_cash_expense_detail || [])
            .forEach(row => {

                total += flt(row.amount);
            });

        await frm.set_value(
            "total_expense_amount",

            flt(
                total,
                precision("total_expense_amount", frm.doc)
            )
        );

        await frm.set_value(
            "remaining_balance",

            flt(
                flt(frm.doc.petty_cash_balance)
                - flt(frm.doc.total_expense_amount),

                precision("remaining_balance", frm.doc)
            )
        );
    },

    // Validate Available Petty Cash Balance

    validate_petty_cash_balance(frm, stop_save = false) {

        const available_balance =
            flt(frm.doc.petty_cash_balance);

        const total_expense =
            flt(frm.doc.total_expense_amount);

        if (total_expense > available_balance) {

            const shortage_amount =
                total_expense - available_balance;

            const message = __(
                "Insufficient Petty Cash Balance."
            ) + "<br><br>" +

            __("Available Balance") + ": " +
            format_currency(available_balance) + "<br>" +

            __("Requested Amount") + ": " +
            format_currency(total_expense) + "<br>" +

            __("Shortage Amount") + ": " +
            format_currency(shortage_amount) + "<br><br>" +

            __(
                "Expense amount cannot exceed the available petty cash balance."
            );

            if (stop_save) {

                frappe.throw(
                    message,
                    __("Insufficient Petty Cash Balance")
                );

            } else {

                frappe.msgprint({

                    title: __("Insufficient Petty Cash Balance"),

                    indicator: "red",

                    message: message
                });
            }
        }
    },

    // Validate Before Save and Submit

    async validate(frm) {

        await frm.trigger("get_petty_cash_balance");

        await frm.trigger("calculate_totals");

        frm.events.validate_petty_cash_balance(
            frm,
            true
        );
    }

});


// Child Table Events

frappe.ui.form.on("Petty Cash Expense Detail", {

    // Fetch Expense Account

    async expense_type(frm, cdt, cdn) {

        const row = locals[cdt][cdn];

        await frappe.model.set_value(
            cdt,
            cdn,
            "expense_account",
            ""
        );

        if (!row.expense_type) {
            return;
        }

        if (!frm.doc.company) {

            frappe.msgprint(
                __("Please select Company first.")
            );

            return;
        }

        const expense_type = row.expense_type;
        const company = frm.doc.company;

        const result = await frappe.call({

            method:
                PETTY_CASH_METHOD + ".get_expense_account",

            args: {

                expense_type: expense_type,

                company: company
            }
        });

        if (
            !locals[cdt]?.[cdn] ||
            row.expense_type !== expense_type ||
            frm.doc.company !== company
        ) {
            return;
        }

        if (result.message) {

            await frappe.model.set_value(
                cdt,
                cdn,
                "expense_account",
                result.message
            );
        }
    },

    // When Amount Changes

    async amount(frm, cdt, cdn) {

        await frm.trigger("calculate_totals");

        if (
            frm.doc.company &&
            frm.doc.location &&
            frm.doc.petty_cash_account &&
            frm.doc.posting_date
        ) {

            frm.events.validate_petty_cash_balance(
                frm,
                false
            );
        }
    },

    // When a New Row is Added

    petty_cash_expense_detail_add(frm, cdt, cdn) {

        return frm.trigger("calculate_totals");
    },

    // When a Row is Removed

    petty_cash_expense_detail_remove(frm, cdt, cdn) {

        return frm.trigger("calculate_totals");
    }

});
