// Lead: a verified lead becomes a Customer (Company or Individual) before any estimation or quote.
// No Deal or Quotation straight from the Lead: the Deal is made from the Quotation (Create Deal).
// No Prospect flow either (alantech_erp/sales/prospect.py).
frappe.ui.form.on("Lead", {
  setup(frm) {
    alantech.mark_salutation_form(frm);
  },
  refresh(frm) {
    // Salutation inside the First Name box, as on the Employee form (salutation_first_name.js)
    alantech.salutation_in_first_name(frm);
    if (frm.is_new()) return;
    // ERPNext adds its Create / Action buttons after this handler runs
    setTimeout(() => {
      frm.remove_custom_button(__("Opportunity"), __("Create"));
      frm.remove_custom_button(__("Quotation"), __("Create"));
      frm.remove_custom_button(__("Prospect"), __("Create"));
      frm.remove_custom_button(__("Add to Prospect"), __("Action"));
    }, 0);
    // Calls, meetings, tasks, notes: Activity menu and panel from public/js/sales_activity.js (CRM C10)
  },
  salutation(frm) {
    alantech.salutation_in_first_name(frm);
    alt_lead_sync_full_name(frm);
  },
  // Full Name (lead_name) follows the name parts while typing, as the server builds it on save
  // (ERPNext Lead.set_full_name). An empty First Name leaves Full Name as it is.
  first_name: (frm) => alt_lead_sync_full_name(frm),
  middle_name: (frm) => alt_lead_sync_full_name(frm),
  last_name: (frm) => alt_lead_sync_full_name(frm),
});

function alt_lead_sync_full_name(frm) {
  if (!frm.doc.first_name) return;
  const full_name = [frm.doc.salutation, frm.doc.first_name, frm.doc.middle_name, frm.doc.last_name]
    .filter(Boolean)
    .join(" ");
  if (frm.doc.lead_name !== full_name) frm.set_value("lead_name", full_name);
}

// Mobile No and WhatsApp: country code picker + mobile number check as on the Employee form
// (employee.js cell_number). The server checks again on save (alantech_erp/sales/lead.py).
const ALT_LEAD_MOBILE_FIELDS = { mobile_no: "Mobile No", whatsapp_no: "WhatsApp" };
const ALT_LEAD_MOBILE_HINT = __("Select the country code, then enter the number");

function alt_lead_check_mobile(frm, fieldname) {
  // The Phone field sets the typed digits first and adds the country code ("+91-...") right
  // after: only the value with the code is checked (a number left without one fails on save)
  const mobile = frm.doc[fieldname] || "";
  const field = frm.fields_dict[fieldname];
  if (!field) return;
  const show = (error) => {
    field.df.invalid = !!error;
    field.set_invalid();
    field.set_description(error ? `<span class="text-danger">${error}</span>` : ALT_LEAD_MOBILE_HINT);
  };
  if (!mobile.startsWith("+")) {
    if (!mobile) show(null);
    return;
  }
  frappe
    .xcall("alantech_erp.setup.employee_validation.check_mobile_number", {
      mobile,
      label: ALT_LEAD_MOBILE_FIELDS[fieldname],
    })
    .then((error) => frm.doc[fieldname] === mobile && show(error));
}

frappe.ui.form.on("Lead", {
  onload(frm) {
    Object.keys(ALT_LEAD_MOBILE_FIELDS).forEach((f) => frm.set_df_property(f, "description", ALT_LEAD_MOBILE_HINT));
    // not used by the sales team: hidden on the Lead form (the values stay on the record)
    ["unsubscribed", "blog_subscriber"].forEach((f) => frm.set_df_property(f, "hidden", 1));
  },
  mobile_no: (frm) => alt_lead_check_mobile(frm, "mobile_no"),
  whatsapp_no: (frm) => alt_lead_check_mobile(frm, "whatsapp_no"),

  // Mobile No / Email ID already used by another lead: Yes moves it to this lead, No cancels the save
  async before_save(frm) {
    if (!frm.doc.mobile_no && !frm.doc.email_id) return;
    const args = { lead: frm.is_new() ? "" : frm.doc.name, mobile_no: frm.doc.mobile_no, email_id: frm.doc.email_id };
    const { message: conflicts } = await frappe.call({
      method: "alantech_erp.sales.lead.find_lead_conflicts",
      args,
    });
    if (!conflicts || !conflicts.length) return;

    const lines = conflicts
      .map((c) => {
        const label = c.field === "mobile_no" ? __("Mobile No") : __("Email ID");
        return `<li>${label} <b>${frappe.utils.escape_html(c.value)}</b> ${__("is with lead")} <b>${frappe.utils.escape_html(c.lead_title)}</b></li>`;
      })
      .join("");
    const message = `<ul>${lines}</ul>${__("Move it to this lead? Yes removes it from the lead above and gives that lead another value from its contact (if it has none, saving stops); No cancels saving.")}`;

    const yes = await new Promise((resolve) => frappe.confirm(message, () => resolve(true), () => resolve(false)));
    if (!yes) {
      frappe.validated = false;
      return;
    }
    await frappe.call({
      method: "alantech_erp.sales.lead.release_lead_values",
      args,
      freeze: true,
    });
  },
});
