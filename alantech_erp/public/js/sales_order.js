// Sales Order: with the Order Types of sales/order_type.py the Delivery Date of the items is mandatory as
// for ERPNext's "Sales" (which its own script checks by that name).
frappe.ui.form.on("Sales Order", {
	onload(frm) {
		// Zoho's defaults on a new order (setup/zoho_sales_order.py, sales/order_status.py)
		if (!frm.is_new() || frm.doc.amended_from) return;
		if (!frm.doc.alt_carrier) frm.doc.alt_carrier = "Air Freight";
		if (!frm.doc.alt_order_status) frm.doc.alt_order_status = "Created";
	},

	setup(frm) {
		if (!frm.cscript.toggle_delivery_date) return;
		frm.cscript.toggle_delivery_date = () => {
			const other = ["Maintenance", "Shopping Cart"].includes(frm.doc.order_type);
			frm.fields_dict.items.grid.toggle_reqd("delivery_date", !other && !frm.doc.skip_delivery_note);
		};
	},
});

// Email to Client on a submitted order: Frappe's email form with To, subject, message (Email Template
// "Sales Order to Client") and the PDF filled in (alantech_erp/sales/quotation_email.py).
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || !frappe.model.can_email("Sales Order", frm)) return;
		frm.add_custom_button(__("Email to Client"), () =>
			frappe
				.xcall("alantech_erp.sales.quotation_email.get_sales_order_email", { name: frm.doc.name })
				.then((mail) => {
					const composer = new frappe.views.CommunicationComposer({
						frm,
						doc: frm.doc,
						title: __("Email Sales Order to Client"),
						recipients: mail.recipients,
						subject: mail.subject,
						message: mail.message,
						attach_document_print: true,
					});
					if (!mail.recipients) {
						frappe.show_alert({ message: __("The client has no email address. Enter it in To."), indicator: "orange" });
						return;
					}
					// To is filled in: close its suggestions, they cover the message
					composer.dialog.$wrapper.one("shown.bs.modal", () =>
						setTimeout(() => composer.dialog.fields_dict.recipients.$input?.trigger("blur"), 300)
					);
				})
				.catch(() => {}) // the server's message is shown
		);
	},
});
