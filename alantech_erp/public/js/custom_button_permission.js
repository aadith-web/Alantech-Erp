// Custom buttons on a form show only when the user can write that document (frm.perm[0].write).
// Read-only actions (Print, Email, Refresh, ...) stay visible for everyone. Applied once here, so
// every add_custom_button call in the desk follows the rule without a change at each call site.
(function () {
	const READ_ONLY_LABELS = ["Print", "Email", "Send Email", "Download", "PDF", "View", "Refresh"];

	function wrapAddCustomButton() {
		const FormProto = frappe.ui.form.Form.prototype;
		if (FormProto.__alt_custom_button_gate) return;
		const original = FormProto.add_custom_button;
		FormProto.add_custom_button = function (label, fn, group) {
			const perm = this.perm && this.perm[0];
			// the Connections dropdown (connections_button.js, employee_grade.js) only opens lists
			const readOnly = READ_ONLY_LABELS.includes(label) || group === __("Connections");
			if (perm && !perm.write && !readOnly) {
				// callers chain .addClass(...) on the result, so return an empty jQuery set
				return $();
			}
			return original.apply(this, arguments);
		};
		FormProto.__alt_custom_button_gate = true;
	}

	if (window.frappe && frappe.ui && frappe.ui.form && frappe.ui.form.Form) {
		wrapAddCustomButton();
	} else {
		$(document).on("app_ready", wrapAddCustomButton);
	}
})();
