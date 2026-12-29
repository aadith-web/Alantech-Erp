// Asset Request (Return): HR records the Asset Inspection before approving, and the approved
// return is received with an Employee Asset Handover, not a bare Asset Movement (ClickUp 14yr2e58th7,
// setup/asset_request_return.py). HRMS's own form script runs first; this adjusts its buttons.

const ALT_RETURN = "alantech_erp.setup.asset_request_return";
const ALT_ISSUE = "alantech_erp.setup.asset_request_issue";
const ALT_INSPECTION = ["alt_condition", "alt_damage_details", "alt_inspected_by", "alt_inspection_date",
	"alt_inspection_remarks"];

frappe.ui.form.on("Asset Request", {
	setup(frm) {
		frm.set_query("alt_issue_asset", () => alt_free_assets(frm));
	},

	asset_category(frm) {
		if (frm.doc.alt_issue_asset) frm.set_value("alt_issue_asset", null);
	},

	refresh(frm) {
		alt_inspection_access(frm);
		alt_issue_refresh(frm);
		if (frm.doc.request_type !== "Return" || frm.doc.docstatus !== 1 || frm.doc.status !== "Approved") return;

		// HRMS adds Create > Asset Movement (or View Asset Movement); a return goes through a handover
		frm.remove_custom_button(__("Asset Movement"), __("Create"));
		frm.remove_custom_button(__("Asset Movement"));
		frappe.db
			.get_value("Employee Asset Handover", { asset_request: frm.doc.name, docstatus: ["!=", 2] }, "name")
			.then(({ message }) => {
				if (message?.name) {
					frm.add_custom_button(__("Employee Asset Handover"), () =>
						frappe.set_route("Form", "Employee Asset Handover", message.name));
					return;
				}
				frm.add_custom_button(__("Employee Asset Handover"), () =>
					frappe.model.open_mapped_doc({ method: `${ALT_RETURN}.make_asset_movement`, frm }), __("Create"));
			});
	},

	status(frm) {
		if (frm.doc.request_type === "Return" && frm.doc.status === "Approved") alt_inspection_defaults(frm);
	},

	alt_condition(frm) {
		if (frm.doc.alt_condition !== "Damaged") frm.set_value("alt_damage_details", "");
		if (frm.doc.alt_condition) alt_inspection_defaults(frm);
	},
});

// Inspected By / Inspection Date default to whoever inspects, today
function alt_inspection_defaults(frm) {
	if (!frm.doc.alt_inspected_by) frm.set_value("alt_inspected_by", frappe.session.user);
	if (!frm.doc.alt_inspection_date) frm.set_value("alt_inspection_date", frappe.datetime.get_today());
}

// only HR (who may approve) fills the inspection; the employee sees it read-only
function alt_inspection_access(frm) {
	const hr = !!(frm.perm && frm.perm[0] && frm.perm[0].submit);
	ALT_INSPECTION.forEach((f) => frm.set_df_property(f, "read_only", hr && frm.doc.docstatus === 0 ? 0 : 1));
}

// --- request for an asset (Issue): approving it hands the asset over (setup/asset_request_issue.py)
function alt_free_assets(frm) {
	return {
		query: `${ALT_ISSUE}.asset_query`,
		filters: { company: frm.doc.company, asset_category: frm.doc.asset_category },
	};
}

function alt_issue_refresh(frm) {
	if (frm.doc.request_type !== "Issue") return;
	const hr = !!(frm.perm && frm.perm[0] && frm.perm[0].submit);
	frm.set_df_property("alt_issue_asset", "read_only", hr && frm.doc.docstatus === 0 ? 0 : 1);
	if (frm.doc.docstatus !== 1 || frm.doc.status !== "Approved") return;

	// HRMS's Create > Asset Movement asks for the asset again and the right to make one; its View button
	// is drawn again below, with the state read now
	frm.remove_custom_button(__("Asset Movement"), __("Create"));
	frm.remove_custom_button(__("Asset Movement"));
	const name = frm.docname;
	frappe.xcall(`${ALT_ISSUE}.get_state`, { name }).then(({ done, can_give }) => {
		if (frm.docname !== name) return;
		if (done) {
			frm.add_custom_button(__(done[0]), () => frappe.set_route("Form", done[0], done[1]));
		}
		if (can_give) frm.add_custom_button(__("Give Asset"), () => alt_give_asset(frm)).addClass("btn-primary");
	});
}

function alt_give_asset(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Give Asset to {0}", [frm.doc.employee_name || frm.doc.employee]),
		fields: [
			{
				fieldname: "asset",
				fieldtype: "Link",
				options: "Asset",
				label: __("Asset to Give"),
				reqd: 1,
				get_query: () => alt_free_assets(frm),
				description: __("Free assets of {0}", [frm.doc.asset_category]),
			},
		],
		primary_action_label: __("Give Asset"),
		primary_action({ asset }) {
			dialog.disable_primary_action();
			frappe
				.xcall(`${ALT_ISSUE}.give_asset`, { name: frm.docname, asset })
				.then(() => {
					dialog.hide();
					frm.reload_doc();
				})
				.catch(() => dialog.enable_primary_action());
		},
	});
	dialog.show();
}
