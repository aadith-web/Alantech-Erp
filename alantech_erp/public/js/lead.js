// Lead: a verified lead becomes a Customer (Company or Individual) before any estimation or quote.
// No Deal or Quotation straight from the Lead: the Deal is made from the Quotation (Create Deal).
// No Prospect flow either (alantech_erp/sales/prospect.py).
frappe.ui.form.on("Lead", {
  setup(frm) {
    alantech.mark_salutation_form(frm);
    alt_lead_only_customer(frm);
  },
  refresh(frm) {
    // Salutation inside the First Name box, as on the Employee form (salutation_first_name.js)
    alantech.salutation_in_first_name(frm);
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

// ERPNext's buttons on a Lead: only Customer, as a button of its own (Create Customer). The others are never
// added; removing them after ERPNext had added them depended on timing. Same for + on the Connections tab.
function alt_lead_only_customer(frm) {
  const hidden = [
    [__("Opportunity"), __("Create")],
    [__("Quotation"), __("Create")],
    [__("Prospect"), __("Create")],
    [__("Add to Prospect"), __("Action")],
  ];
  const add = frm.add_custom_button;
  frm.add_custom_button = function (label, action, group) {
    if (hidden.some(([l, g]) => l === label && g === group)) return;
    if (label === __("Customer") && group === __("Create")) {
      return add.call(this, __("Create Customer"), action);
    }
    return add.apply(this, arguments);
  };
  frm.can_make_methods = { ...frm.can_make_methods, Opportunity: () => false, Quotation: () => false };
}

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

  // Mobile No / Email ID already used by another lead: not saved, with a link to that lead (new tab)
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
        const title = frappe.utils.escape_html(c.lead_title);
        // no link to a lead of another team (the server leaves its ID out)
        const lead = c.lead
          ? `<a href="${frappe.utils.get_form_link("Lead", c.lead)}" target="_blank" rel="noopener"><b>${title}</b></a>`
          : `<b>${title}</b>`;
        return `<li>${label} <b>${frappe.utils.escape_html(c.value)}</b> ${__("is with lead")} ${lead}</li>`;
      })
      .join("");
    frappe.validated = false;
    frappe.msgprint({
      title: __("Lead Already Exists"),
      indicator: "orange",
      message: `<ul>${lines}</ul>${__("Open the existing lead, or change the value here to save.")}`,
    });
  },
});

// Deal, Quotation, Lost Quotation and Converted are set by their document (sales/lead.py check_status_by_hand):
// they are not in the list, except the one the Lead has now.
const ALT_LEAD_SET_BY_DOCUMENT = ["Opportunity", "Quotation", "Lost Quotation", "Converted"];
frappe.ui.form.on("Lead", {
	refresh(frm) {
		const df = frappe.meta.get_docfield("Lead", "status"); // the field itself, with every option
		const options = String(df?.options || "").split("\n");
		frm.set_df_property(
			"status",
			"options",
			options.filter((o) => o === frm.doc.status || !ALT_LEAD_SET_BY_DOCUMENT.includes(o))
		);
	},
});

// A Converted Lead is read only; its Customer is where changes are made. Checked again on the server
// (sales/lead.py check_converted_is_read_only). Notes and activities stay open.
frappe.ui.form.on("Lead", {
	refresh(frm) {
		const locked = !frm.is_new() && frm.doc.status === "Converted";
		$(frm.wrapper).toggleClass("alt-lead-converted", locked);
		if (!locked) return;
		frm.set_read_only();
		frm.disable_save();
		const customer = frm.doc.__onload?.is_customer;
		const link = customer ? frappe.utils.get_form_link("Customer", customer, true, frappe.utils.escape_html(customer)) : "";
		frm.set_intro(
			customer
				? __("This Lead is converted and read only. Make changes in Customer {0}.", [link])
				: __("This Lead is converted and read only."),
			"blue"
		);
	},
});

// Territory is mandatory and picked by the user: a new Lead does not start with the site's default territory
// "All Territories" (setup/lead_mandatory.py)
frappe.ui.form.on("Lead", {
	onload(frm) {
		if (frm.is_new() && frm.doc.territory === "All Territories") frm.doc.territory = "";
	},
});
