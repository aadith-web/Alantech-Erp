// Payment Entry form script (hooks.py > doctype_js)
// Pending bills popup for all suppliers (data source: Accounts Payable report)

frappe.ui.form.on("Payment Entry", {
  refresh(frm) {
    if (!is_supplier_payment(frm)) return;
    frm.add_custom_button(__("Pending Bills"), () => show_pending_bills(frm));
    auto_open(frm);
  },
  payment_type(frm) {
    if (is_supplier_payment(frm)) frm.refresh();
  },
  party_type(frm) {
    if (is_supplier_payment(frm)) frm.refresh();
  },
});

function is_supplier_payment(frm) {
  return (
    frm.doc.docstatus === 0 &&
    frm.doc.payment_type === "Pay" &&
    (!frm.doc.party_type || frm.doc.party_type === "Supplier")
  );
}

// Open automatically once for each new payment
function auto_open(frm) {
  if (!frm.is_new() || frm.bills_popup_shown === frm.doc.name) return;
  frm.bills_popup_shown = frm.doc.name;
  show_pending_bills(frm);
}

// One report call returns the pending bills of all suppliers
async function fetch_payables(frm) {
  const report_date = frm.doc.posting_date || frappe.datetime.get_today();
  const r = await frappe.call({
    method: "frappe.desk.query_report.run",
    args: {
      report_name: "Accounts Payable",
      filters: {
        company: frm.doc.company,
        report_date,
        party_type: "Supplier",
        ageing_based_on: "Due Date",
      },
      ignore_prepared_report: 1,
    },
    freeze: true,
    freeze_message: __("Loading pending bills..."),
  });
  // Skip the report's own total row and blank rows
  return ((r.message && r.message.result) || [])
    .filter((row) => !Array.isArray(row) && row.voucher_no && row.party)
    .map((row) => ({
      ...row,
      supplier_name: row.supplier_name || row.party,
      bill_no: row.bill_no || row.voucher_no,
      days_overdue:
        flt(row.outstanding) > 0 && row.due_date
          ? Math.max(frappe.datetime.get_diff(report_date, row.due_date), 0)
          : 0,
    }));
}

async function show_pending_bills(frm) {
  if (!frm.doc.company) {
    frappe.msgprint(__("Select a Company first."));
    return;
  }
  const rows = await fetch_payables(frm);
  rows.forEach((row, i) => (row._id = i));
  rows.sort(
    (a, b) =>
      String(a.party).localeCompare(String(b.party)) ||
      String(a.due_date || "9999").localeCompare(String(b.due_date || "9999"))
  );

  const selected = new Set();
  const currency = frappe.get_doc(":Company", frm.doc.company).default_currency;
  let dialog;

  dialog = new frappe.ui.Dialog({
    title: __("Pending Supplier Bills"),
    size: "extra-large",
    fields: [
      {
        fieldname: "supplier",
        fieldtype: "Link",
        options: "Supplier",
        label: __("Filter by Supplier"),
        onchange: () => render(),
      },
      { fieldname: "bills", fieldtype: "HTML" },
    ],
    primary_action_label: __("Add Selected to Payment"),
    primary_action: async () => {
      const picked = rows.filter((row) => selected.has(row._id));
      if (!picked.length) {
        frappe.msgprint(__("Select at least one bill."));
        return;
      }
      const suppliers = new Set(picked.map((row) => row.party));
      if (suppliers.size > 1) {
        frappe.msgprint(__("One payment can pay only one supplier."));
        return;
      }
      if (frm.doc.party && !suppliers.has(frm.doc.party)) {
        frappe.msgprint(__("This payment is for {0}. Select only that supplier's bills.", [frm.doc.party]));
        return;
      }
      dialog.hide();
      await add_to_payment(frm, picked);
    },
    secondary_action_label: __("Close"),
    secondary_action: () => dialog.hide(),
  });

  const money = (value) => format_currency(value || 0, currency);
  const text = (value) => frappe.utils.escape_html(String(value || ""));
  const date = (value) => (value ? frappe.datetime.str_to_user(value) : "-");
  const sum = (list) => list.reduce((total, row) => total + flt(row.outstanding), 0);

  function render() {
    const supplier = dialog.get_value("supplier");
    const visible = rows.filter((row) => !supplier || row.party === supplier);
    // Drop ticks on rows hidden by the filter
    const visible_ids = new Set(visible.map((row) => row._id));
    selected.forEach((id) => visible_ids.has(id) || selected.delete(id));

    const bills = visible.filter((row) => flt(row.outstanding) > 0);
    const credits = visible.filter((row) => flt(row.outstanding) < 0);

    let body = "";
    const parties = [...new Set(visible.map((row) => row.party))];
    parties.forEach((party) => {
      const party_rows = visible.filter((row) => row.party === party);
      party_rows.forEach((row) => {
        const pickable =
          flt(row.outstanding) > 0 &&
          ["Purchase Invoice", "Journal Entry"].includes(row.voucher_type);
        body += `<tr>
					<td>${pickable ? `<input type="checkbox" data-id="${row._id}" ${selected.has(row._id) ? "checked" : ""}>` : ""}</td>
					<td>${text(row.supplier_name)}</td>
					<td>${text(row.bill_no)}<br>
						<small class="text-muted">${text(row.voucher_type)}: ${text(row.voucher_no)}</small></td>
					<td>${date(row.bill_date || row.posting_date)}</td>
					<td>${date(row.due_date)}</td>
					<td class="text-right">${row.days_overdue}</td>
					<td class="text-right">${money(row.invoiced)}</td>
					<td class="text-right">${money(row.paid)}</td>
					<td class="text-right">${money(row.credit_note)}</td>
					<td class="text-right">${money(row.outstanding)}</td>
				</tr>`;
      });
      body += `<tr><th colspan="9" class="text-right">${__("Supplier Net")}</th>
				<th class="text-right">${money(sum(party_rows))}</th></tr>`;
    });

    const headers = ["", "Supplier", "Bill No", "Bill Date", "Due Date", "Days Overdue", "Bill Amount", "Paid", "Debit Note", "Outstanding"];
    dialog.fields_dict.bills.$wrapper.html(`
			<div style="max-height: 55vh; overflow: auto">
				<table class="table table-bordered table-sm">
					<thead><tr>${headers.map((h) => `<th>${h ? __(h) : ""}</th>`).join("")}</tr></thead>
					<tbody>${body || `<tr><td colspan="10">${__("No pending bills.")}</td></tr>`}</tbody>
				</table>
			</div>
			<div class="text-right">
				<div>${__("Pending Bills")}: <b>${money(sum(bills))}</b></div>
				<div>${__("Advances and Credits")}: <b>${money(sum(credits))}</b></div>
				<div>${__("Net Payable (matches report)")}: <b>${money(sum(visible))}</b></div>
			</div>`);
  }

  dialog.fields_dict.bills.$wrapper.on("change", "input[type=checkbox]", function () {
    const id = Number(this.dataset.id);
    this.checked ? selected.add(id) : selected.delete(id);
  });

  dialog.show();
  if (frm.doc.party) await dialog.set_value("supplier", frm.doc.party);
  render();
}

// Wait until ERPNext has filled the supplier's payable account
function wait_for_party_account(frm) {
  return new Promise((resolve, reject) => {
    let tries = 0;
    const timer = setInterval(() => {
      if (frm.doc.paid_to && frm.doc.paid_to_account_currency && !frm.set_party_account_based_on_party) {
        clearInterval(timer);
        frappe.after_ajax(resolve);
      } else if (++tries > 100) {
        clearInterval(timer);
        frappe.msgprint(__("Could not load the supplier account. Please try again."));
        reject();
      }
    }, 100);
  });
}

async function add_to_payment(frm, picked) {
  await frm.set_value("party_type", "Supplier");
  await frm.set_value("party", picked[0].party);
  await wait_for_party_account(frm);

  // A payment can use only one payable account
  const usable = picked.filter((row) => row.party_account === frm.doc.paid_to);
  const references = [];
  for (const row of usable) {
    const r = await frappe.call({
      method: "erpnext.accounts.doctype.payment_entry.payment_entry.get_reference_details",
      args: {
        reference_doctype: row.voucher_type,
        reference_name: row.voucher_no,
        party_account_currency: frm.doc.paid_to_account_currency,
        party_type: "Supplier",
        party: row.party,
      },
    });
    references.push({ row, details: r.message });
  }

  const total = references.reduce((sum, ref) => sum + flt(ref.details.outstanding_amount), 0);
  frm.clear_table("references");
  frm.refresh_field("references");

  // Fill the amount only when bank and supplier account use the same currency
  const bank_currency = frm.doc.paid_from_account_currency;
  if (!bank_currency || bank_currency === frm.doc.paid_to_account_currency) {
    await frm.set_value("paid_amount", total);
    await frm.set_value("received_amount", total);
    await new Promise((resolve) => frappe.after_ajax(resolve));
  }

  references.forEach(({ row, details }) => {
    frm.add_child("references", {
      reference_doctype: row.voucher_type,
      reference_name: row.voucher_no,
      bill_no: details.bill_no,
      due_date: details.due_date || row.due_date,
      total_amount: details.total_amount,
      outstanding_amount: details.outstanding_amount,
      allocated_amount: details.outstanding_amount,
      exchange_rate: details.exchange_rate,
    });
  });
  frm.refresh_field("references");
  // Keep allocations if the paid amount is changed later
  frappe.flags.allocate_payment_amount = true;
  frm.events.set_total_allocated_amount(frm);

  if (usable.length < picked.length) {
    frappe.msgprint(__("Some bills use a different payable account. Pay them in a separate payment."));
  }
}