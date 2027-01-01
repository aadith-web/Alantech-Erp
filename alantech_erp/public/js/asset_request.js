// Asset Request (Return): HR records the Asset Inspection before approving, and the approved
// return is received with an Employee Asset Handover, not a bare Asset Movement (ClickUp 14yr2e58th7,
// setup/asset_request_return.py). HRMS's own form script runs first; this adjusts its buttons.

const ALT_RETURN = "alantech_erp.setup.asset_request_return";
const ALT_ISSUE = "alantech_erp.setup.asset_request_issue";
const ALT_INSPECTION = ["alt_condition", "alt_damage_details", "alt_inspected_by", "alt_inspection_date",
	"alt_inspection_remarks", "alt_recover_from_salary", "alt_deduction_amount"];

frappe.ui.form.on("Asset Request", {
	setup(frm) {
		frm.set_query("alt_issue_asset", () => alt_free_assets(frm));
	},

	asset_category(frm) {
		if (frm.doc.alt_issue_asset) frm.set_value("alt_issue_asset", null);
	},

	refresh(frm) {
		alt_employee_access(frm);
		alt_inspection_access(frm);
		alt_own_request(frm);
		frm.set_df_property("alt_return_qty", "read_only", frm.doc.docstatus === 0 ? 0 : 1);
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

	// Approved / Rejected counts only once submitted; saved only, the request looked approved while nothing was given
	after_save(frm) {
		if (frm.doc.docstatus !== 0 || !["Approved", "Rejected"].includes(frm.doc.status) || !frm.perm?.[0]?.submit) return;
		setTimeout(() => frm.doc.docstatus === 0 && !frm.is_dirty() && frm.savesubmit(), 300);
	},

	status(frm) {
		if (frm.doc.request_type === "Return" && frm.doc.status === "Approved") alt_inspection_defaults(frm);
	},

	alt_condition(frm) {
		if (frm.doc.alt_condition !== "Damaged") frm.set_value("alt_damage_details", "");
		if (frm.doc.alt_condition) alt_inspection_defaults(frm);
		alt_deduction_default(frm);
	},

	alt_recover_from_salary(frm) {
		alt_deduction_default(frm);
	},

	alt_return_qty(frm) {
		const held = cint(frm.doc.alt_held_qty);
		if (held > 1 && (cint(frm.doc.alt_return_qty) < 1 || cint(frm.doc.alt_return_qty) > held)) {
			frappe.show_alert({ message: __("Enter a quantity from 1 to {0}.", [held]), indicator: "orange" });
			frm.set_value("alt_return_qty", held);
			return;
		}
		if (flt(frm.doc.alt_deduction_amount)) alt_deduction_default(frm, true);
	},
});

// Damaged: the amount recovered from salary, seen and changed by HR before approving
function alt_deduction_default(frm, again) {
	const { asset, alt_condition, alt_recover_from_salary, alt_return_qty, docstatus } = frm.doc;
	if (docstatus !== 0) return;
	if (alt_condition !== "Damaged" || !cint(alt_recover_from_salary)) {
		if (flt(frm.doc.alt_deduction_amount)) frm.set_value("alt_deduction_amount", 0);
		return;
	}
	if (!asset || (flt(frm.doc.alt_deduction_amount) && !again)) return;
	frappe
		.xcall("alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction.get_asset_details", {
			asset, qty: cint(alt_return_qty) || 1,
		})
		.then((d) => {
			if (frm.doc.asset === asset && frm.doc.alt_condition === "Damaged") frm.set_value("alt_deduction_amount", d?.asset_value || 0);
		});
}

// somebody else approves HR's own request (setup/employee_profile_assets.py)
function alt_own_request(frm) {
	if (frm.is_new() || frm.doc.docstatus !== 0 || !frm.perm?.[0]?.submit) return;
	if (!frappe.boot.alantech_employee || frm.doc.employee !== frappe.boot.alantech_employee) return;
	frm.set_df_property("status", "read_only", 1);
	frm.set_intro(__("This is your own request: another HR user or the Managing Director approves it."), "blue");
}

// An employee asks for themselves: Employee is their own record and Status stays as it is, both
// read-only. HR (who may approve) and System Manager keep both fields. The server refuses the same
// changes (setup/asset_request_employee.py).
function alt_employee_access(frm) {
	const hr = !!(frm.perm && frm.perm[0] && frm.perm[0].submit);
	if (hr || frappe.user.has_role("System Manager")) return;
	["employee", "status"].forEach((f) => frm.set_df_property(f, "read_only", 1));
	// filled from their own record and still saved
	["employee_name", "department", "company"].forEach((f) => frm.set_df_property(f, "hidden", 1));
	alt_employee_code_only(frm);
	if (!frm.is_new()) return;

	const me = frappe.boot.alantech_employee || ""; // employee_self_service/boot.py
	if (!me) frm.set_intro(__("Your login is not linked to an active Employee record. Ask HR to link it."), "orange");
	// Company and Department are fetched from the employee
	if ((frm.doc.employee || "") !== me) frm.set_value("employee", me);
	if (frm.doc.status !== "Open") frm.set_value("status", "Open");
}

// The read-only Employee shows the employee code only (HR-EMP-00074), not "code: name".
// alantech_branding (linkName.js) puts the name below an Employee link; that line is hidden here.
function alt_employee_code_only(frm) {
	const control = frm.get_field("employee");
	if (!control.__alt_code_only) {
		control.__alt_code_only = true;
		frappe.dom.set_style(
			".alt-code-only .at-link-name { display: none !important; }",
			"alt-code-only-style",
		);
		control.$wrapper.addClass("alt-code-only");
		const set_disp_area = control.set_disp_area;
		control.set_disp_area = function (...args) {
			set_disp_area.apply(this, args);
			if (!this.disp_area || !frm.doc.employee) return;
			const link = $(this.disp_area).find("a");
			(link.length ? link : $(this.disp_area)).text(frm.doc.employee);
		};
	}
	frm.refresh_field("employee");
}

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
	frappe.xcall(`${ALT_ISSUE}.get_state`, { name }).then((state) => {
		const { done, can_give } = state;
		if (frm.docname !== name) return;
		if (done) {
			frm.add_custom_button(__(done[0]), () => frappe.set_route("Form", done[0], done[1]));
		}
		if (can_give) frm.add_custom_button(__("Give Asset"), () =>
			window.alantech_give_asset(state, () => frm.reload_doc())).addClass("btn-primary");
	});
}
