// Uniform Deduction (ClickUp 14yr2e58xa2): raised when an employee resigns within the Uniform
// Deduction Period of a uniform issue. An HR Manager confirms it (Additional Salary created and
// submitted) or skips it (nothing deducted; can still be confirmed later).

frappe.ui.form.on("Uniform Deduction", {
	refresh(frm) {
		const can_decide = frappe.user.has_role(["HR Manager", "System Manager"]);
		const status = frm.doc.status;
		if (status === "Pending Confirmation") {
			frm.dashboard.set_headline_alert(
				__("Nothing is deducted unless an HR Manager confirms this deduction."), "orange"
			);
		}
		if (can_decide && !frm.is_new() && ["Pending Confirmation", "Skipped"].includes(status)) {
			frm.add_custom_button(__("Confirm"), () => alt_ud_confirm(frm)).addClass("btn-primary");
		}
		if (can_decide && !frm.is_new() && status === "Pending Confirmation") {
			frm.add_custom_button(__("Skip"), () => alt_ud_skip(frm));
		}
		if (frm.doc.additional_salary) {
			frm.add_custom_button(
				__("Additional Salary"),
				() => frappe.set_route("Form", "Additional Salary", frm.doc.additional_salary),
				__("View")
			);
		}
		frm.add_custom_button(__("Employee"), () => frappe.set_route("Form", "Employee", frm.doc.employee), __("View"));
	},
});

function alt_ud_confirm(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Confirm Uniform Deduction"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__("{0} will be deducted from the salary of {1} with an Additional Salary.", [
					"<b>" + __("Deduction Amount") + "</b>",
					frappe.utils.escape_html(frm.doc.employee_name || frm.doc.employee),
				])}</p>`,
			},
			{ fieldname: "deduction_amount", fieldtype: "Currency", label: __("Deduction Amount"), reqd: 1,
				options: "currency", default: frm.doc.deduction_amount },
			{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks"), default: frm.doc.remarks },
		],
		primary_action_label: __("Confirm"),
		primary_action(values) {
			if (flt(values.deduction_amount) <= 0) {
				frappe.msgprint(__("Enter a Deduction Amount above zero to confirm."));
				return;
			}
			dialog.hide();
			frm.call({ method: "confirm", doc: frm.doc, args: values, freeze: true }).then(() => {
				frappe.show_alert({ message: __("Uniform deduction confirmed."), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	dialog.show();
}

function alt_ud_skip(frm) {
	frappe.prompt(
		[{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks") }],
		(values) =>
			frm.call({ method: "skip", doc: frm.doc, args: values, freeze: true }).then(() => {
				frappe.show_alert({ message: __("Uniform deduction skipped: nothing is deducted."), indicator: "orange" });
				frm.reload_doc();
			}),
		__("Skip Uniform Deduction"),
		__("Skip")
	);
}
