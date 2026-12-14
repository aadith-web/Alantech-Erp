// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

const SETTINGS_API = "alantech_erp.alantech.doctype.uniform_issue_settings.uniform_issue_settings.get_uniform_defaults";
const EMPLOYEE_API = "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.get_employee_details";
const ITEM_API = "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.get_item_details";

frappe.ui.form.on("Employee Uniform Issue", {
  setup(frm) {
    // the Stock Entry is made on submit and cancelled with this document: skip the "cancel all linked" prompt
    frm.ignore_doctypes_on_cancel_all = ["Stock Entry"];

    frm.set_query("employee", () => ({ filters: { status: "Active" } }));

    // Source "Reissue Request": only Approved requests, of the employee once one is chosen
    frm.set_query("uniform_reissue_request", () => {
      const filters = { status: "Approved" };
      if (frm.doc.employee) filters.employee = frm.doc.employee;
      return { filters };
    });

    frm.set_query("source_warehouse", () => {
      const filters = { disabled: 0, is_group: 0 };
      if (frm.doc.company) filters.company = frm.doc.company;
      return { filters };
    });

    // Only uniform items: stock items from the Uniform Item Group in the settings (if one is set)
    frm.set_query("item_code", "items", () => {
      const filters = { disabled: 0, is_stock_item: 1 };
      if (frm._uniform_item_group) {
        filters.item_group = ["descendants of (inclusive)", frm._uniform_item_group];
      }
      return { filters };
    });
  },

  onload(frm) {
    // Amend copies the cancelled original's Stock Entry; the amended issue gets its own on submit
    if (frm.is_new() && frm.doc.stock_entry) {
      frm.doc.stock_entry = null;
    }
    if (frm.is_new() && !frm.doc.company) {
      frm.set_value("company", frappe.defaults.get_user_default("Company"));
    }
    load_defaults(frm);
  },

  company(frm) {
    if (frm.is_new()) load_defaults(frm, true);
  },

  // HR switched the deduction by hand: kept on save (the server ignores it from anyone else)
  salary_deduction_applicable(frm) {
    if (frappe.user.has_role(["HR User", "HR Manager", "System Manager"]) && frm.doc.docstatus === 0) {
      // changed from the automatic value -> Deduction Change Reason appears and is mandatory;
      // switched back -> the override (and its reason) goes away
      const auto = frm._auto_deduction === undefined ? (frm.doc.salary_deduction_applicable ? 0 : 1) : frm._auto_deduction;
      frm.set_value("deduction_set_manually", (frm.doc.salary_deduction_applicable ? 1 : 0) !== auto ? 1 : 0);
    }
  },

  refresh(frm) {
    const is_hr = frappe.user.has_role(["HR User", "HR Manager", "System Manager"]);
    frm.set_df_property("salary_deduction_applicable", "read_only", is_hr ? 0 : 1);
    // the automatic value, as last saved (an override stores the opposite of it)
    const saved = frm.doc.salary_deduction_applicable ? 1 : 0;
    frm._auto_deduction = frm.doc.deduction_set_manually ? 1 - saved : saved;
    if (frm.doc.salary_deduction_applicable && frm.doc.source !== "Regular") {
      frm.dashboard.set_headline_alert(
        __("Salary deduction applicable: {0} {1}", [
          format_currency(frm.doc.deduction_amount),
          frappe.utils.escape_html(frm.doc.deduction_basis || ""),
        ]),
        "orange"
      );
    }
    if (frm.doc.uniform_reissue_request) {
      frm.add_custom_button(__("Uniform Reissue Request"),
        () => frappe.set_route("Form", "Uniform Reissue Request", frm.doc.uniform_reissue_request), __("View"));
    }
    if (frm.doc.additional_salary) {
      frm.add_custom_button(__("Additional Salary"),
        () => frappe.set_route("Form", "Additional Salary", frm.doc.additional_salary), __("View"));
    }
  },

  source(frm) {
    if (frm.doc.source !== "Reissue Request" && frm.doc.uniform_reissue_request) {
      frm.set_value("uniform_reissue_request", "");
    }
  },

  // the request gives the employee, the item and the reason
  uniform_reissue_request(frm) {
    const name = frm.doc.uniform_reissue_request;
    if (!name) return;
    frappe.db
      .get_value("Uniform Reissue Request", name, ["employee", "uniform_item", "size", "qty", "reason", "reason_detail"])
      .then(({ message: req }) => {
        if (!req) return;
        frm.set_value({ reissue_reason: req.reason, reason_detail: req.reason_detail });
        if (frm.doc.employee !== req.employee) frm.set_value("employee", req.employee);
        frm.clear_table("items");
        const row = frm.add_child("items", { size: req.size, qty: req.qty });
        frm.refresh_field("items");
        frappe.model.set_value(row.doctype, row.name, "item_code", req.uniform_item);
      });
  },

  // not fetch_from: Stock roles may only select employees, so the details come from the server
  employee(frm) {
    if (!frm.doc.employee) {
      frm.set_value({ employee_name: "", department: "", designation: "" });
      return;
    }
    frappe.call({ method: EMPLOYEE_API, args: { employee: frm.doc.employee } }).then(({ message }) => {
      frm.set_value({
        employee_name: message.employee_name || "",
        department: message.department || "",
        designation: message.designation || "",
      });
    });
  },

  source_warehouse(frm) {
    refresh_rates(frm);
  },
});

frappe.ui.form.on("Employee Uniform Issue Item", {
  item_code(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row.item_code) return;
    frappe
      .call({ method: ITEM_API, args: { item_code: row.item_code, warehouse: frm.doc.source_warehouse } })
      .then(({ message }) => {
        frappe.model.set_value(cdt, cdn, {
          item_name: message.item_name,
          uom: message.uom,
          rate: message.rate,
        });
      });
  },

  qty(frm, cdt, cdn) {
    update_row(frm, cdt, cdn);
  },

  rate(frm, cdt, cdn) {
    update_row(frm, cdt, cdn);
  },

  items_remove(frm) {
    calculate_totals(frm);
  },
});

// Defaults come from Uniform Issue Settings; the settings also give the uniform item group for the item filter.
function load_defaults(frm, force) {
  frappe.call({ method: SETTINGS_API, args: { company: frm.doc.company } }).then(({ message }) => {
    frm._uniform_item_group = message.uniform_item_group;
    if (frm.is_new() && message.default_source_warehouse && (force || !frm.doc.source_warehouse)) {
      frm.set_value("source_warehouse", message.default_source_warehouse);
    }
  });
}

function update_row(frm, cdt, cdn) {
  const row = locals[cdt][cdn];
  frappe.model.set_value(cdt, cdn, "amount", flt(row.qty) * flt(row.rate));
  calculate_totals(frm);
}

function calculate_totals(frm) {
  let total_qty = 0;
  let total_amount = 0;
  (frm.doc.items || []).forEach((row) => {
    total_qty += flt(row.qty);
    total_amount += flt(row.qty) * flt(row.rate);
  });
  frm.set_value({ total_qty, total_amount });
}

// A new warehouse can change the valuation rate of every row
function refresh_rates(frm) {
  const rows = (frm.doc.items || []).filter((row) => row.item_code);
  Promise.all(
    rows.map((row) =>
      frappe.call({ method: ITEM_API, args: { item_code: row.item_code, warehouse: frm.doc.source_warehouse } })
    )
  ).then((results) => {
    rows.forEach((row, i) => frappe.model.set_value(row.doctype, row.name, "rate", results[i].message.rate));
  });
}