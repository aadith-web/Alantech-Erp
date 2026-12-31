// Customer (Company = Zoho Account, Individual = Zoho Contact): Estimation and Quotation are made
// for the customer; the Deal comes from the Quotation.
// Tax Type (alantech_erp/sales/customer.py): Local -> GSTIN mandatory (optional for an Individual,
// and for a customer whose GST Category is Unregistered)
// and an address with that GSTIN; Overseas -> GST Category Overseas, no GSTIN, Default Currency.
// CRM-F04: Mobile No and Email ID mandatory and unique (sales/customer_unique.py); Company:
// Territory and Industry mandatory; Customer Type / Tax Type / GSTIN locked after
// the first submitted transaction (except for a Sales Manager).

const ALT_LOCAL = "Local";
const ALT_OVERSEAS = "Overseas";
const ALT_INDIVIDUAL = "Individual";
const ALT_LOCKED_FIELDS = ["customer_type", "alt_tax_type", "gstin"];

// The site's only company; null when there are more.
function alt_only_company() {
	const companies = Object.keys(locals[":Company"] || {});
	return companies.length === 1 ? companies[0] : null;
}

// Default Accounts (a ledger per company) is only for a site with more than one company. With one, ERPNext takes the
// account of the Customer Group, else the Company's Default Receivable Account. A customer that already has rows keeps
// showing them, since they still decide its ledger.
function alt_toggle_default_accounts(frm) {
	frm.toggle_display("default_receivable_accounts", !alt_only_company() || !!(frm.doc.accounts || []).length);
}

// Credit limit with one company: three fields instead of the table Credit & Overdue Limits. The table's row for the
// company, which ERPNext's credit check reads, is kept behind them (setup/customer_credit_limit.py).
const ALT_CREDIT_FIELDS = {
	alt_credit_limit: "credit_limit",
	alt_overdue_limit: "overdue_billing_threshold",
	alt_bypass_credit_check: "bypass_credit_limit_check",
};

function alt_show_credit_fields(frm) {
	if (!frm.fields_dict.alt_credit_section) return; // before the first migrate
	const company = alt_only_company();
	const rows = frm.doc.credit_limits || [];
	const simple = !!company && rows.every((row) => row.company === company);
	// the section itself stays: the Payment Terms Template is in it too
	frm.toggle_display(Object.keys(ALT_CREDIT_FIELDS), simple);
	frm.toggle_display("credit_limit_section", !simple);
	if (!simple) return;
	for (const [field, source] of Object.entries(ALT_CREDIT_FIELDS)) {
		frm.doc[field] = flt(rows[0]?.[source]);
		frm.refresh_field(field);
	}
}

function alt_write_credit_row(frm) {
	const company = alt_only_company();
	if (!company) return;
	const values = {};
	for (const [field, source] of Object.entries(ALT_CREDIT_FIELDS)) values[source] = flt(frm.doc[field]);
	const row = (frm.doc.credit_limits || []).find((r) => r.company === company);
	if (Object.values(values).some(Boolean)) Object.assign(row || frm.add_child("credit_limits", { company }), values);
	else if (row) frm.get_field("credit_limits").grid.grid_rows_by_docname[row.name]?.remove();
	frm.refresh_field("credit_limits");
	frm.dirty();
}

frappe.ui.form.on(
	"Customer",
	Object.fromEntries(Object.keys(ALT_CREDIT_FIELDS).map((field) => [field, (frm) => alt_write_credit_row(frm)]))
);

// Create > Payment Entry is for these roles (ACCOUNTS_ROLES in setup/customer_layout.py)
const ALT_ACCOUNTS_ROLES = [
	"Accounts User",
	"Accounts Manager",
	"Accounts Head",
	"Accounts Executive",
	"Accountant",
	"Finance Manager",
];

frappe.ui.form.on("Customer", {
	setup(frm) {
		// no Rename (page title, sidebar pencil) once the customer has an invoice
		const can_rename = frm.toolbar.can_rename;
		frm.toolbar.can_rename = function () {
			return !alt_name_locked(frm) && can_rename.apply(this, arguments);
		};
	},

	refresh(frm) {
		// Billing Currency starts as the system currency; the user can change it
		if (frm.is_new() && frm.fields_dict.default_currency && !frm.doc.default_currency) {
			frm.set_value("default_currency", frappe.defaults.get_default("currency"));
		}
		alt_apply_tax_type(frm);
		alt_apply_customer_type(frm);
		alt_apply_lock(frm);
		alt_show_name_lock(frm);
		alt_toggle_default_accounts(frm);
		alt_show_credit_fields(frm);
		if (frm.is_new() || frm.doc.disabled) return;
		// Create menu: not used for a customer (ERPNext adds these after this handler runs)
		setTimeout(() => {
			frm.remove_custom_button(__("Loan Application"), __("Create"));
			frm.remove_custom_button(__("Pricing Rule"), __("Create"));
			const accounts = frappe.user.has_role(ALT_ACCOUNTS_ROLES) && frappe.model.can_create("Payment Entry");
			if (!accounts) frm.remove_custom_button(__("Payment Entry"), __("Create"));
		}, 0);
		alt_deal_button(frm);
		if (frappe.model.can_create("Estimation")) {
			frm.add_custom_button(
				__("Estimation"),
				() =>
					frappe.new_doc("Estimation", {
						customer: frm.doc.name,
						customer_name: frm.doc.customer_name,
						sales_user: frm.doc.account_manager || frm.doc.owner,
					}),
				__("Create")
			);
		}
		// if (frm.doc.alt_customer_stage === "Account") {
		// 	frm.set_intro(__("Account: becomes a Customer with its first confirmed Sales Order."), "blue");
		// }
		alt_show_address_prompt(frm);
	},

	alt_first_name(frm) {
		alt_join_name(frm);
	},

	alt_last_name(frm) {
		alt_join_name(frm);
	},

	lead_name(frm) {
		alt_industry_from_lead(frm);
		alt_details_from_lead(frm);
	},

	customer_type(frm) {
		alt_apply_customer_type(frm);
		alt_industry_from_lead(frm);
		alt_join_name(frm);
		alt_apply_tax_type(frm);
		if (frm.doc.customer_type === ALT_INDIVIDUAL && frm.doc.alt_tax_type === ALT_LOCAL && !frm.doc.gstin && frm.fields_dict.gst_category) {
			frm.set_value("gst_category", "Unregistered");
		}
	},

	alt_tax_type(frm) {
		const tax_type = frm.doc.alt_tax_type;
		if (frm.fields_dict.gst_category) {
			if (tax_type === ALT_OVERSEAS) {
				frm.set_value("gst_category", "Overseas");
				if (frm.doc.gstin) frm.set_value("gstin", "");
			} else if (tax_type === ALT_LOCAL && frm.doc.customer_type === ALT_INDIVIDUAL && !frm.doc.gstin) {
				frm.set_value("gst_category", "Unregistered");
			} else if (tax_type === ALT_LOCAL && ["", "Overseas"].includes(frm.doc.gst_category || "")) {
				frm.set_value("gst_category", "Registered Regular");
			}
		}
		alt_apply_tax_type(frm);
	},

	// keep Customer classification in step with GST Category; Local + Unregistered: no GSTIN needed
	gst_category(frm) {
		const overseas = frm.doc.gst_category === "Overseas";
		if (overseas && frm.doc.alt_tax_type !== ALT_OVERSEAS) {
			frm.set_value("alt_tax_type", ALT_OVERSEAS);
		} else if (!overseas && frm.doc.alt_tax_type === ALT_OVERSEAS) {
			frm.set_value("alt_tax_type", ALT_LOCAL);
		}
		alt_apply_tax_type(frm);
	},

	// Mobile No / Email ID already held by another customer: not saved, with a link to that customer (new tab)
	async before_save(frm) {
		if (!frm.doc.mobile_no && !frm.doc.email_id) return;
		const { message: conflicts } = await frappe.call({
			method: "alantech_erp.sales.customer_unique.find_contact_conflicts",
			args: { customer: frm.is_new() ? "" : frm.doc.name, mobile_no: frm.doc.mobile_no, email_id: frm.doc.email_id },
		});
		if (!conflicts || !conflicts.length) return;

		const lines = conflicts
			.map((c) => {
				const label = c.field === "mobile_no" ? __("Mobile No") : __("Email ID");
				const title = frappe.utils.escape_html(c.customer_name || c.customer);
				// no link to a customer of another team (the server leaves its ID out)
				const customer = c.customer
					? `<a href="${frappe.utils.get_form_link("Customer", c.customer)}" target="_blank" rel="noopener"><b>${title}</b></a>`
					: `<b>${title}</b>`;
				return `<li>${label} <b>${frappe.utils.escape_html(c.value)}</b> ${__("is with customer")} ${customer}</li>`;
			})
			.join("");
		frappe.validated = false;
		frappe.msgprint({
			title: __("Customer Already Exists"),
			indicator: "orange",
			message: `<ul>${lines}</ul>${__("Open the existing customer, or change the value here to save.")}`,
		});
	},

	after_save(frm) {
		// a new Local customer without an address from the quick entry or its Lead: add it now
		const problem = frm.doc.__onload && frm.doc.__onload.alt_address_problem;
		if (frm.doc.alt_tax_type === ALT_LOCAL && problem && !frm.doc.disabled) {
			frappe.confirm(
				`${frappe.utils.escape_html(problem)}<br><br>${__("Add the address now?")}`,
				() => alt_new_address(frm)
			);
		}
	},
});

function alt_apply_tax_type(frm) {
	const local = frm.doc.alt_tax_type === ALT_LOCAL;
	if (frm.fields_dict.gstin) {
		frm.toggle_reqd("gstin", alt_gstin_needed(frm.doc));
		frm.set_df_property("gstin", "read_only", frm.doc.alt_tax_type === ALT_OVERSEAS ? 1 : 0);
	}
	if (frm.fields_dict.default_currency) {
		frm.toggle_reqd("default_currency", frm.doc.alt_tax_type === ALT_OVERSEAS);
	}
	// Overseas: hide the Indian tax fields
	const show = frm.doc.gst_category !== "Overseas";
	for (const field of ["gstin", "pan", "tax_category", "tax_withholding_group", "tax_withholding_category"]) {
		if (frm.fields_dict[field]) frm.toggle_display(field, show);
	}
}

// Local customers registered under GST need a GSTIN; not an Individual or GST Category Unregistered
function alt_gstin_needed(doc) {
	return doc.alt_tax_type === ALT_LOCAL && doc.customer_type !== ALT_INDIVIDUAL && doc.gst_category !== "Unregistered";
}

function alt_apply_customer_type(frm) {
	const company = frm.doc.customer_type !== ALT_INDIVIDUAL;
	// Individual: Customer Name comes from First Name and Last Name (setup/customer_individual.py)
	if (frm.fields_dict.customer_name) frm.set_df_property("customer_name", "read_only", company && !alt_name_locked(frm) ? 0 : 1);
	for (const field of ["territory", "industry"]) {
		if (frm.fields_dict[field]) frm.toggle_reqd(field, company);
	}
	if (frm.is_new()) {
		for (const field of ["mobile_no", "email_id"]) {
			if (frm.fields_dict[field]) frm.toggle_reqd(field, true);
		}
	}
}

// a new Company customer: the Industry of its Lead, unless one is chosen (sales/customer.py industry_from_lead)
function alt_industry_from_lead(frm) {
	const lead = frm.doc.lead_name;
	const wanted = () => frm.is_new() && frm.doc.lead_name === lead && !frm.doc.industry && frm.doc.customer_type !== ALT_INDIVIDUAL;
	if (!lead || !wanted()) return;
	frappe.db.get_value("Lead", lead, "industry").then(({ message }) => {
		if (message?.industry && wanted()) frm.set_value("industry", message.industry);
	});
}

// a Lead picked on a new customer: its Territory and, for an Individual, its names, where none is chosen
// (sales/customer.py territory_from_lead, name_from_lead)
function alt_details_from_lead(frm) {
	const lead = frm.doc.lead_name;
	if (!lead || !frm.is_new()) return;
	frappe.db.get_value("Lead", lead, ["territory", "first_name", "middle_name", "last_name"]).then(({ message: m }) => {
		if (!m || !frm.is_new() || frm.doc.lead_name !== lead) return;
		if (m.territory && ["", "All Territories"].includes(frm.doc.territory || "")) frm.set_value("territory", m.territory);
		if (frm.doc.customer_type !== ALT_INDIVIDUAL || frm.doc.alt_first_name || frm.doc.alt_last_name) return;
		frm.set_value({ alt_first_name: [m.first_name, m.middle_name].filter(Boolean).join(" "), alt_last_name: m.last_name });
	});
}

// a submitted Sales Invoice fixes the name (sales/customer.py validate_name_lock)
function alt_name_locked(frm) {
	return !frm.is_new() && !!(frm.doc.__onload && frm.doc.__onload.alt_name_locked);
}

function alt_show_name_lock(frm) {
	const locked = alt_name_locked(frm);
	for (const field of ["alt_first_name", "alt_last_name"]) {
		if (frm.fields_dict[field]) frm.set_df_property(field, "read_only", locked ? 1 : 0);
	}
	if (locked) {
		frm.dashboard.set_headline_alert(
			frappe.utils.escape_html(__("Name cannot be edited since invoice is generated.")),
			"orange"
		);
	}
}

function alt_join_name(frm) {
	if (frm.doc.customer_type !== ALT_INDIVIDUAL) return;
	const name = [frm.doc.alt_first_name, frm.doc.alt_last_name].map((p) => (p || "").trim()).filter(Boolean).join(" ");
	if (name && name !== frm.doc.customer_name) frm.set_value("customer_name", name);
}

// Create > Deal, hidden while the customer has a Deal that is not lost or cancelled: that one is under View
// (sales/deal_flow.py)
function alt_deal_button(frm) {
	const name = frm.doc.name;
	const create = () => frappe.model.open_mapped_doc({ method: "alantech_erp.sales.deal_flow.make_deal", frm });
	frm.__alt_can_deal = false;
	frm.can_make_methods = { ...frm.can_make_methods, Opportunity: () => frm.__alt_can_deal }; // + in Connections
	// ERPNext's own one makes a Deal whatever there is; "Opportunity" reads Deal here
	if (frm.make_methods) delete frm.make_methods.Opportunity;
	const drop = () => frm.remove_custom_button(__("Opportunity"), __("Create"));
	setTimeout(drop, 0);
	frappe.xcall("alantech_erp.sales.deal_flow.customer_state", { customer: name }).then((state) => {
		if (frm.doc.name !== name) return;
		drop();
		frm.__alt_can_deal = state.can_create;
		frm.make_methods = { ...frm.make_methods, Opportunity: create };
		if (state.can_create && frappe.model.can_create("Opportunity")) {
			const $item = frm.add_custom_button(__("Deal"), create, __("Create"));
			$item && $item.prependTo($item.parent());
		} else if (state.can_open) {
			frm.add_custom_button(__("Deal"), () => frappe.set_route("Form", "Opportunity", state.deal), __("View"));
		}
	});
}

function alt_apply_lock(frm) {
	// Customer Type / Tax Type / GSTIN after the first submitted transaction (sales/customer.py)
	const locked_by = frm.doc.__onload && frm.doc.__onload.alt_locked_by;
	if (!locked_by || frm.is_new()) return;
	for (const field of ALT_LOCKED_FIELDS) {
		if (frm.fields_dict[field]) frm.set_df_property(field, "read_only", 1);
	}
	frm.set_df_property(
		"alt_tax_type",
		"description",
		__("Customer Type, Tax Type and GSTIN are fixed after the first submitted {0}. A Sales Manager can change them.", [__(locked_by)])
	);
}

function alt_show_address_prompt(frm) {
	const problem = frm.doc.__onload && frm.doc.__onload.alt_address_problem;
	if (frm.doc.alt_tax_type !== ALT_LOCAL || !problem) return;
	frm.set_intro(frappe.utils.escape_html(problem), "red");
	frm.add_custom_button(__("Add GST Address"), () => alt_new_address(frm)).addClass("btn-primary");
}

function alt_new_address(frm) {
	// links the new address to this customer (Address form / India Compliance quick entry)
	frappe.dynamic_link = { doc: frm.doc, fieldname: "name", doctype: "Customer" };
	frappe.new_doc("Address", {
		address_title: frm.doc.customer_name,
		address_type: "Billing",
		is_primary_address: 1,
		country: "India",
		gstin: frm.doc.gstin,
		gst_category: frm.doc.gst_category,
	});
}
