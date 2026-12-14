// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Uniform Reissue Request (ClickUp 14yr2e590xt): employee requests -> HR approves / rejects ->
// store issues the uniform (Employee Uniform Issue, Source "Reissue Request").

const URR_MODULE = "alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request";
const URR_HR_ROLES = ["HR User", "HR Manager", "System Manager"];

frappe.ui.form.on("Uniform Reissue Request", {
	setup(frm) {
		frm.set_query("uniform_item", () => ({ query: `${URR_MODULE}.uniform_item_query` }));
		frm.set_query("employee", () => {
			const filters = { status: "Active" };
			if (!frappe.user.has_role(URR_HR_ROLES)) filters.user_id = frappe.session.user;
			return { filters };
		});
	},

	onload(frm) {
		// opened with the employee already filled (e.g. from the Employee list): work the deduction out now
		if (frm.is_new() && frm.doc.employee) urr_estimate(frm);
		// an employee raising their own request: the employee is the signed-in user
		if (frm.is_new() && !frm.doc.employee) {
			frappe.db.get_value("Employee", { user_id: frappe.session.user, status: "Active" }, "name").then(({ message }) => {
				if (message && message.name) frm.set_value("employee", message.name);
			});
		}
	},

	// the deduction fields are automatic: shown as soon as the inputs are there, not only after save
	employee(frm) { urr_estimate(frm); },
	uniform_item(frm) { urr_estimate(frm); },
	qty(frm) { urr_estimate(frm); },
	deduction_change_reason(frm) { urr_estimate(frm); },

	// HR switched it by hand: keep HR's choice (the server ignores it from anyone else)
	salary_deduction_applicable(frm) {
		if (frm._urr_auto || !frappe.user.has_role(URR_HR_ROLES)) return;
		frm.set_value("deduction_set_manually", 1);
		urr_estimate(frm);
	},

	refresh(frm) {
		const is_hr = frappe.user.has_role(URR_HR_ROLES);
		const status = frm.doc.status;
		frm.set_df_property("salary_deduction_applicable", "read_only", is_hr ? 0 : 1);
		// Status is set by the buttons and shown as the badge next to the title (and in the list), so
		// the read-only field is not shown on the form, to anyone
		frm.toggle_display("status", false);
		frm.set_intro("");
		if (frm.is_new()) return;

		if (status === "Draft") {
			frm.set_intro(__("Send the request for approval when it is ready. HR approves or rejects it."), "blue");
			if (frm.perm[0] && frm.perm[0].write) {
				frm.add_custom_button(__("Send for Approval"), () => urr_action(frm, "send_for_approval",
					__("Request sent to HR for approval."))).addClass("btn-primary");
			}
		}
		if (status === "Pending" && is_hr) {
			frm.add_custom_button(__("Approve"), () => urr_action(frm, "approve", __("Request approved."))).addClass("btn-primary");
			frm.add_custom_button(__("Reject"), () => urr_reject(frm));
		}
		if (status === "Pending" && !is_hr) {
			frm.set_intro(__("Waiting for HR approval."), "orange");
		}
		if (status === "Approved") {
			frm.set_intro(__("Approved. The store issues the uniform from stock."), "blue");
			if (frappe.model.can_create("Employee Uniform Issue")) {
				frm.add_custom_button(__("Issue Uniform"), () => frappe.model.open_mapped_doc({
					method: `${URR_MODULE}.make_uniform_issue`, frm,
				})).addClass("btn-primary");
			}
		}
		if (status === "Rejected" && frm.doc.rejection_reason) {
			frm.set_intro(__("Rejected: {0}", [frappe.utils.escape_html(frm.doc.rejection_reason)]), "red");
		}
		if (is_hr && frm.doc.salary_deduction_applicable && ["Draft", "Pending", "Approved"].includes(status)) {
			frm.dashboard.set_headline_alert(
				__("Salary deduction applicable: {0}", [frappe.utils.escape_html(frm.doc.deduction_basis || "")]), "orange"
			);
		}
		if (frm.doc.employee_uniform_issue) {
			frm.add_custom_button(__("Employee Uniform Issue"),
				() => frappe.set_route("Form", "Employee Uniform Issue", frm.doc.employee_uniform_issue), __("View"));
		}
	},
});

function urr_action(frm, method, message) {
	frm.call({ method, doc: frm.doc, freeze: true }).then(() => {
		frappe.show_alert({ message, indicator: "green" });
		frm.reload_doc();
	});
}

function urr_reject(frm) {
	frappe.prompt(
		{ fieldname: "rejection_reason", fieldtype: "Small Text", label: __("Rejection Reason"), reqd: 1 },
		(values) => {
			frm.call({ method: "reject", doc: frm.doc, args: values, freeze: true }).then(() => {
				frappe.show_alert({ message: __("Request rejected."), indicator: "red" });
				frm.reload_doc();
			});
		},
		__("Reject Uniform Reissue Request"),
		__("Reject")
	);
}

function urr_estimate(frm) {
	const { employee, uniform_item, qty, request_date, status } = frm.doc;
	// the deduction is HR's: employees do not see it (permlevel 1)
	if (!frappe.user.has_role(URR_HR_ROLES)) return;
	if (!employee || !["Draft", "Pending", "Approved", undefined].includes(status)) return;
	const manual = frm.doc.deduction_set_manually ? (frm.doc.salary_deduction_applicable ? 1 : 0) : null;
	const reason = frm.doc.deduction_change_reason;
	// the server answers deduction_set_manually = 0 when HR's choice is the automatic value again
	frappe
		.call({ method: `${URR_MODULE}.get_deduction_estimate`, args: { employee, uniform_item, qty, request_date, manual, reason } })
		.then(({ message }) => {
			if (!message || !Object.keys(message).length) return;
			frm._urr_auto = true; // our own update, not HR switching the toggle
			return frm.set_value(message).finally(() => { frm._urr_auto = false; });
		});
}
