
// MSME Payment Reminder Popup
(() => {

    const METHOD =
        "alantech_erp.utils.msme_notification.get_pending_msme_alerts";

    const esc = (value) =>
        frappe.utils.escape_html(String(value ?? ""));

    let checking = false;
    let popup_open = false;

    function get_key(row) {
        return `${row.invoice_type}:${row.invoice_name}:${row.payment_deadline}`;
    }

function show_alert(rows, storage_key, seen) {

    popup_open = true;

    const details = rows.map((row) => {

        const amount = format_currency(
            row.outstanding_amount,
            row.currency
        );

        const link = frappe.utils.get_form_link(
            row.invoice_type,
            row.invoice_name
        );

        return `
            <tr>
                <td>
                    <a href="${esc(link)}">
                        ${esc(row.invoice_name)}
                    </a>
                </td>
                <td>${esc(row.party_name)}</td>
                <td>${esc(amount)}</td>
                <td>${esc(
                    frappe.datetime.str_to_user(
                        row.payment_deadline
                    )
                )}</td>
            </tr>
        `;

    }).join("");

    const dialog = new frappe.ui.Dialog({

        title: __("MSME Payment Reminder"),

        size: "large",

        fields: [
            {
                fieldtype: "HTML",
                fieldname: "alert_details"
            }
        ],

        primary_action_label: __("OK"),

        primary_action: () => {

            const acknowledged = [
                ...new Set([
                    ...seen,
                    ...rows.map(get_key)
                ])
            ];

            try {
                sessionStorage.setItem(
                    storage_key,
                    JSON.stringify(acknowledged)
                );
            } catch (e) {
                console.error(e);
            }

            dialog.hide();
        }
    });

    dialog.fields_dict.alert_details.$wrapper.html(`
        <p>
            The following MSME invoices
            are due for payment tomorrow.
        </p>

        <table class="table table-bordered">
            <thead>
                <tr>
                    <th>Invoice</th>
                    <th>Party</th>
                    <th>Outstanding</th>
                    <th>Deadline</th>
                </tr>
            </thead>

            <tbody>
                ${details}
            </tbody>
        </table>

        <p>Please take the necessary action.</p>
    `);

    dialog.$wrapper.one("hidden.bs.modal", () => {
        popup_open = false;
    });

    dialog.show();
}

    async function check_alerts() {

        if (document.hidden || checking || popup_open) {
            return;
        }

        checking = true;

        try {

            const rows = await frappe.xcall(METHOD);

            const storage_key =
                `alt_msme_reminded:${frappe.session.user}`;

            let seen = [];

            try {
                seen = JSON.parse(
                    sessionStorage.getItem(storage_key)
                ) || [];
            } catch (e) {
                seen = [];
            }

            const fresh = (rows || []).filter(
                (row) => !seen.includes(get_key(row))
            );

            if (fresh.length) {
                show_alert(fresh, storage_key, seen);
            }

        } catch (error) {

            console.error("MSME Alert Error:", error);

        } finally {

            checking = false;
        }
    }

    $(document).one("app_ready", () => {

        check_alerts();

        setInterval(check_alerts, 5 * 60 * 1000);

    });

})();