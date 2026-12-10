// Contact quick entry opened from a Customer (Address & Contact tab, "+ Contact"): for a Company
// customer the Company Name is filled with the customer's name. An Individual is left as it is.
// frappe.dynamic_link is set by the Customer form just before the dialog opens (address_and_contact.js).
(() => {
	frappe.provide("frappe.ui.form");

	function wrap(Base) {
		if (!Base || Base.__alt_company_name) return Base;

		class AltContactQuickEntryForm extends Base {
			render_dialog() {
				super.render_dialog();
				const link = frappe.dynamic_link;
				const customer = link && link.doctype === "Customer" ? link.doc : null;
				if (!customer || customer.customer_type === "Individual" || !customer.customer_name) return;
				if (!this.dialog || !this.dialog.fields_dict.company_name) return;
				if (!this.dialog.get_value("company_name")) {
					this.dialog.set_value("company_name", customer.customer_name);
				}
			}
		}
		AltContactQuickEntryForm.__alt_company_name = true;
		return AltContactQuickEntryForm;
	}

	frappe.ui.form.ContactQuickEntryForm = wrap(frappe.ui.form.ContactQuickEntryForm || frappe.ui.form.QuickEntryForm);
})();
