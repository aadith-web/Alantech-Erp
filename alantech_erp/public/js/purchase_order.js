// Purchase Order: operations approver picker and Change Approver (sales/approval_routing.py APPROVALS).
frappe.ui.form.on("Purchase Order", {
	setup(frm) {
		frm.set_query("alt_ops_manager", () => ({
			query: "alantech_erp.sales.approval_routing.approver_query",
			filters: { role: "Operations Manager Approver" },
		}));
	},

	refresh(frm) {
		po_add_change_approver_button(frm);
	},

	// Submit / Approve: popup to pick the approver of the step the action moves to (approval_picker.js)
	before_workflow_action(frm) {
		return alantech.approval.pick_next(frm, frm.selected_workflow_action);
	},
});

const PO_WAITING_STATES = ["Pending Operations Approval", "Pending Finance Approval", "Pending Managing Director Approval"];

// Only the operations step has a single approver, so only that step offers Change Approver.
function po_add_change_approver_button(frm) {
	if (frm.is_new() || frm.doc.docstatus !== 0 || !PO_WAITING_STATES.includes(frm.doc.workflow_state)) return;
	frappe.call({
		method: "alantech_erp.sales.approval_routing.pending_approver",
		args: { doctype: frm.doc.doctype, name: frm.doc.name },
		callback(r) {
			const step = r.message;
			if (!step || !step.acting) return;
			if (frappe.session.user !== step.acting && !frappe.user_roles.includes("System Manager")) return;
			frm.add_custom_button(__("Change Approver"), () => po_show_change_approver(frm, step));
			// all approvals for a period, not only this order (Approval Delegation)
			frm.add_custom_button(__("Delegate Approvals"), () =>
				frappe.new_doc("Approval Delegation", { manager: step.acting })
			);
		},
	});
}

function po_show_change_approver(frm, step) {
	const dialog = new frappe.ui.Dialog({
		title: __("Change Approver"),
		fields: [
			{
				fieldname: "new_user",
				fieldtype: "Link",
				options: "User",
				label: __("New Approver"),
				reqd: 1,
				get_query: () => ({
					query: "alantech_erp.sales.approval_routing.approver_query",
					filters: { role: step.role },
				}),
			},
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				reqd: 1,
				description: __("For example: on leave, travelling, conflict of interest"),
			},
		],
		primary_action_label: __("Change"),
		primary_action(values) {
			frappe.call({
				method: "alantech_erp.sales.approval_routing.change_approver",
				args: { doctype: frm.doc.doctype, name: frm.doc.name, new_user: values.new_user, reason: values.reason },
				freeze: true,
				callback() {
					dialog.hide();
					frm.reload_doc();
				},
			});
		},
	});
	dialog.show();
}
