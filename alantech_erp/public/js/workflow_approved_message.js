// Workflow: after an approval (an action whose name starts with "Approve") the form shows an
// "Approved successfully" confirmation, for every doctype. Frappe's own handler, frappe.ui.form.States
// .handle_workflow_action, does the same steps but shows nothing on success; this copy keeps those steps
// and adds the confirmation once the workflow action has been applied.
(() => {
	const APPROVE = /^approve/i;
	const REJECT = /^reject/i;

	function install() {
		const States = frappe.ui && frappe.ui.form && frappe.ui.form.States;
		if (!States || States.prototype.__alt_approved_msg) return;
		States.prototype.__alt_approved_msg = true;

		States.prototype.handle_workflow_action = function (transition) {
			const frm = this.frm;
			const action = transition.action;
			frappe.dom.freeze();
			frm.selected_workflow_action = action;
			frm.script_manager
				.trigger("before_workflow_action")
				.then(() =>
					frappe.xcall("frappe.model.workflow.apply_workflow", {
						doc: frm.doc,
						action,
					}),
				)
				.then((doc) => {
					frappe.model.sync(doc);
					frm.refresh();
					frm.selected_workflow_action = null;
					frm.script_manager.trigger("after_workflow_action");
					if (APPROVE.test(action)) {
						frappe.show_alert({ message: __("Approved successfully"), indicator: "green" }, 5);
					} else if (REJECT.test(action)) {
						frappe.show_alert({ message: __("Rejected successfully"), indicator: "red" }, 5);
					}
				})
				.finally(() => {
					frappe.dom.unfreeze();
				});
		};
	}

	// the form classes load with the desk, so try now and again once the app is ready
	install();
	$(document).on("app_ready", install);
})();
