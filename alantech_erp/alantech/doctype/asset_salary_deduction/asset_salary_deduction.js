// Asset Salary Deduction (ClickUp 14yr2e58x82): recover a missing or damaged asset's value from salary.
// The amount starts at the asset's value after depreciation; submit creates the Additional Salary.

const ALT_ASD = "alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction";

frappe.ui.form.on("Asset Salary Deduction", {
	setup(frm) {
		frm.ignore_doctypes_on_cancel_all = ["Additional Salary", "Employee Asset Handover"];
		frm.set_query("employee", () => ({ filters: { status: ["!=", "Inactive"] } }));
		// only assets the employee still holds (the server refuses any other)
		frm.set_query("asset", () => ({
			query: "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.asset_query",
			filters: { transaction_type: "Receipt", employee: frm.doc.employee, company: frm.doc.company },
		}));
	},

	refresh(frm) {
		frm.toggle_enable(["employee", "asset", "qty", "reason"], !frm.doc.employee_asset_handover && frm.doc.docstatus === 0);
		if (frm.doc.additional_salary) {
			frm.add_custom_button(__("Additional Salary"), () => frappe.set_route("Form", "Additional Salary", frm.doc.additional_salary), __("View"));
		}
		if (frm.doc.employee_asset_handover) {
			frm.add_custom_button(__("Employee Asset Handover"), () => frappe.set_route("Form", "Employee Asset Handover", frm.doc.employee_asset_handover), __("View"));
		}
	},

	employee(frm) {
		frm.set_value("asset", null);
		if (!frm.doc.employee) return;
		// first unprocessed payroll date; a Left / relieved employee is still deducted (ClickUp 14yr2e595ga)
		frappe.xcall("alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction.get_payroll_date", {
			employee: frm.doc.employee,
		}).then((date) => date && frm.set_value("payroll_date", date));
	},

	asset(frm) {
		alt_asd_fetch(frm, true);
	},

	qty(frm) {
		alt_asd_fetch(frm, true);
	},
});

function alt_asd_fetch(frm, set_amount) {
	if (!frm.doc.asset) {
		frm.set_value({ asset_name: "", asset_value: 0 });
		return;
	}
	frappe.xcall(`${ALT_ASD}.get_asset_details`, { asset: frm.doc.asset, employee: frm.doc.employee || null, qty: frm.doc.qty || 1 })
		.then((d) => {
			if (!d || !d.asset_name) return;
			const values = { asset_name: d.asset_name, asset_value: d.asset_value };
			if (!d.grouped && cint(frm.doc.qty) !== 1) values.qty = 1;
			if (set_amount) values.deduction_amount = d.asset_value;
			frm.set_value(values);
			frm.toggle_enable("qty", d.grouped && !frm.doc.employee_asset_handover);
		});
}
