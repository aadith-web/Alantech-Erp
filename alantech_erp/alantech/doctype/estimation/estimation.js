// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Costing formulas live in public/js/estimation_pricing.js.
// Estimation is made for a Customer (Company / Individual); the Quotation is made from it once submitted.

const ALT_EST_METHOD = "alantech_erp.alantech.doctype.estimation.estimation";

frappe.ui.form.on("Estimation", {
	setup(frm) {
		frm.set_query("customer", () => ({ filters: { disabled: 0 } }));
		frm.set_query("contact_person", () => ({
			query: "frappe.contacts.doctype.contact.contact.contact_query",
			filters: { link_doctype: "Customer", link_name: frm.doc.customer || "" },
		}));
		frm.set_query("plant_assembly", () => ({ filters: { disabled: 0 } }));
		frm.set_query("quote_item", () => ({ filters: { is_sales_item: 1, disabled: 0 } }));
		frm.set_query("item_code", "items", () => ({ filters: { disabled: 0, has_variants: 0 } }));
		frm.set_query("sub_assembly", "sections", () => ({ filters: { disabled: 0 } }));
	},

	refresh(frm) {
		alantech.estimation.sync_sections(frm);

		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Add Sub Assembly"), () => add_sub_assembly(frm), __("Cost Sheet"));
			if ((frm.doc.items || []).length || (frm.doc.expenses || []).length) {
				frm.add_custom_button(__("Remove Unused Rows"), () => remove_zero_rows(frm), __("Cost Sheet"));
			}
		}

		if (!frm.is_new() && frappe.model.can_create("Technical Offer")) {
			frm.add_custom_button(
				__("Technical Offer"),
				() => frappe.model.open_mapped_doc({ method: `${ALT_EST_METHOD}.make_technical_offer`, frm }),
				__("Create")
			);
		}
		if (frm.doc.docstatus === 1 && frappe.model.can_create("Quotation")) {
			const add = () => {
				frm.add_custom_button(
					__("Quotation"),
					() => frappe.model.open_mapped_doc({ method: `${ALT_EST_METHOD}.make_quotation`, frm }),
					__("Create")
				);
				frm.page.set_inner_btn_group_as_primary(__("Create"));
			};
			// its Deal has one quotation at a time (sales/deal_flow.py)
			if (!frm.doc.opportunity) add();
			else {
				const name = frm.doc.name;
				frappe.xcall("alantech_erp.sales.deal_flow.deal_state", { deal: frm.doc.opportunity }).then((state) => {
					if (frm.doc.name !== name) return;
					if (!state.quotation) add();
					else frm.add_custom_button(__("Quotation"), () => frappe.set_route("Form", "Quotation", state.quotation), __("View"));
				});
			}
		}
		if (frm.doc.opportunity && !frm.is_new()) {
			frm.add_custom_button(__("Deal"), () => frappe.set_route("Form", "Opportunity", frm.doc.opportunity), __("View"));
		}
		if (!frm.is_new() && frappe.model.can_create("Plant Assembly")) {
			frm.add_custom_button(__("Save as Plant Assembly"), () => save_as_assembly(frm), __("Create"));
		}
	},

	customer(frm) {
		frm.set_value("contact_person", null);
		if (frm.doc.opportunity) frm.set_value("opportunity", null); // the Deal of the other customer
		// Campaign (CRM C24): the customer's campaign, unless one is already chosen
		if (frm.doc.customer && !frm.doc.utm_campaign) {
			frappe.db.get_value("Customer", frm.doc.customer, "alt_campaign").then(({ message }) => {
				if (message && message.alt_campaign && !frm.doc.utm_campaign) {
					frm.set_value("utm_campaign", message.alt_campaign);
				}
			});
		}
	},

	plant_assembly(frm) {
		if (!frm.doc.plant_assembly || frm.doc.docstatus !== 0) return;
		const load = () =>
			frm.call("apply_plant_assembly").then(() => {
				frm.dirty();
				alantech.estimation.sync_sections(frm);
				frm.refresh_fields();
				frappe.show_alert({
					message: __("Loaded Plant Assembly {0}", [frappe.utils.escape_html(frm.doc.plant_assembly)]),
					indicator: "green",
				});
			});

		if ((frm.doc.items || []).length || (frm.doc.expenses || []).length || (frm.doc.sections || []).length) {
			frappe.confirm(
				__("Replace the sub assemblies, items and other expenses with Plant Assembly {0}?", [
					frappe.utils.escape_html(frm.doc.plant_assembly),
				]),
				load
			);
		} else {
			load();
		}
	},
});

// Item of the Item master on a row: its description, unit, make and cost (estimation.py item_cost)
frappe.ui.form.on("Estimation Item", {
	item_code(frm, cdt, cdn) {
		const code = locals[cdt][cdn].item_code;
		if (!code) return;
		frappe
			.xcall(`${ALT_EST_METHOD}.item_cost`, {
				item_code: code,
				currency: frm.doc.currency,
				company: frm.doc.company,
				date: frm.doc.estimation_date,
			})
			.then((d) => {
				if (locals[cdt]?.[cdn]?.item_code !== code) return; // another item by now
				const values = { cost_head: d.cost_head, uom: d.uom, unit_cost: d.unit_cost };
				if (d.make) values.make = d.make;
				frappe.model.set_value(cdt, cdn, values);
				frappe.show_alert(
					d.source
						? { message: __("Unit Cost of {0} from its {1}", [frappe.utils.escape_html(code), d.source]), indicator: "green" }
						: { message: __("{0} has no purchase rate yet. Enter its Unit Cost.", [frappe.utils.escape_html(code)]), indicator: "orange" }
				);
			});
	},
});

function add_sub_assembly(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add Sub Assembly"),
		fields: [
			{
				fieldname: "sub_assembly",
				fieldtype: "Link",
				options: "Sub Assembly",
				label: __("Sub Assembly"),
				reqd: 1,
				get_query: () => ({ filters: { disabled: 0 } }),
				onchange() {
					const name = dialog.get_value("sub_assembly");
					if (!name) return;
					frappe.db.get_value("Sub Assembly", name, ["offer_title", "default_pricing_mode"]).then(({ message }) => {
						if (!message) return;
						dialog.set_value("section_title", message.offer_title || name);
						dialog.set_value("pricing_mode", message.default_pricing_mode || "Included");
					});
				},
			},
			{
				fieldname: "section_title",
				fieldtype: "Data",
				label: __("Section Title"),
				description: __("Use a new title to add the same sub assembly again, e.g. RO System - RO 2"),
			},
			{
				fieldname: "pricing_mode",
				fieldtype: "Select",
				label: __("Pricing"),
				options: ["Included", "Separate Line", "Optional"],
				default: "Included",
			},
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			frm.call("add_sub_assembly", values).then(() => {
				dialog.hide();
				frm.dirty();
				alantech.estimation.sync_sections(frm);
				frm.refresh_fields();
			});
		},
	});
	dialog.show();
}

function remove_zero_rows(frm) {
	frappe.confirm(__("Remove items and expenses with no quantity or no cost?"), () =>
		frm.call("remove_zero_rows").then(({ message }) => {
			frm.dirty();
			frm.refresh_fields();
			frappe.show_alert({ message: __("Removed {0} rows", [message || 0]), indicator: "green" });
		})
	);
}

function save_as_assembly(frm) {
	frappe.prompt(
		{
			fieldname: "assembly_name",
			fieldtype: "Data",
			label: __("Assembly Name"),
			reqd: 1,
			default: frm.doc.plant_type,
			description: __("Plant type, e.g. UF + RO + EDI 160 m³/h"),
		},
		({ assembly_name }) =>
			frappe
				.call(`${ALT_EST_METHOD}.make_plant_assembly`, { source_name: frm.doc.name, assembly_name })
				.then(({ message }) => {
					let msg = __("Plant Assembly {0} saved", [message.name]);
					if (message.skipped.length) {
						msg += ". " + __("Left out (no Sub Assembly): {0}", [message.skipped.join(", ")]);
					}
					frappe.show_alert({ message: msg, indicator: "green" });
				}),
		__("Save as Plant Assembly"),
		__("Save")
	);
}
