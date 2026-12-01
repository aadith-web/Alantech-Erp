// Asset Request (Return): HR records the Asset Inspection before approving, and the approved
// return is received with an Employee Asset Handover, not a bare Asset Movement (ClickUp 14yr2e58th7,
// setup/asset_request_return.py). HRMS's own form script runs first; this adjusts its buttons.

const ALT_RETURN = "alantech_erp.setup.asset_request_return";
const ALT_INSPECTION = ["alt_condition", "alt_damage_details", "alt_inspected_by", "alt_inspection_date",
	"alt_inspection_remarks"];

frappe.ui.form.on("Asset Request", {
	refresh(frm) {
		alt_inspection_access(frm);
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
