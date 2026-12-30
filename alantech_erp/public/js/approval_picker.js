// Approver popup for any approval workflow (sales/approval_routing.py next_picker / set_picked_approver).
// Before a workflow action that moves to a step with a picked approver, ask who approves that step.
// The same popup serves Quotation and Purchase Order. Resolves when the action may run, rejects
// when the user cancels (no workflow action).
frappe.provide("alantech.approval");

alantech.approval.pick_next = function (frm, action) {
	return new Promise((resolve, reject) => {
		frappe.call({
			method: "alantech_erp.sales.approval_routing.next_picker",
			args: { doctype: frm.doc.doctype, name: frm.doc.name, action },
			callback({ message: picker }) {
				if (!picker) return resolve();
				frappe.dom.unfreeze(); // the workflow froze the page; the popup has to be usable
				let done = false;
				const dialog = new frappe.ui.Dialog({
					title: __("Pick the Approver"),
					fields: [
						{
							fieldname: "user",
							fieldtype: "Link",
							options: "User",
							label: picker.label,
							description: picker.another
								? __("You made this document, so another {0} approves it. Leave or cover is applied automatically.", [__(picker.role)])
								: __("Who approves next (role: {0}). Leave or cover is applied automatically.", [__(picker.role)]),
							reqd: 1,
							default: picker.default,
							filter_description: __("Users with the {0} role", [__(picker.role)]),
							get_query: () => ({
								query: "alantech_erp.sales.approval_routing.approver_query",
								filters: { role: picker.role, exclude: picker.exclude },
							}),
						},
					],
					primary_action_label: __("Continue"),
					primary_action({ user }) {
						done = true;
						dialog.hide();
						frappe
							.call({
								method: "alantech_erp.sales.approval_routing.set_picked_approver",
								args: { doctype: frm.doc.doctype, name: frm.doc.name, action, user },
								freeze: true,
							})
							.then(() => {
								frappe.dom.freeze(); // balanced by the workflow's own unfreeze
								resolve();
							}, reject);
					},
				});
				dialog.onhide = () => {
					if (!done) reject(); // cancelled: no workflow action
				};
				dialog.show();
			},
		});
	});
};
