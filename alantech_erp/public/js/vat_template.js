// Sales Taxes and Charges Template on the sales documents: "VAT 5%" (setup/vat_template.py) is offered
// always, except for a customer known to be Local (Customer classification): no VAT inside India. So it is there
// before a customer is picked and for a Lead too. It is never filled by itself.
(() => {
	const VAT = "VAT 5%";
	const customer_of = (frm) =>
		frm.doc.customer || (frm.doc.quotation_to === "Customer" ? frm.doc.party_name : null) || "";

	const load = async (frm) => {
		const customer = customer_of(frm);
		if (frm.__alt_vat_customer === customer) return;
		frm.__alt_vat_customer = customer;
		frm.__alt_local = false;
		if (!customer) return;
		const { message } = await frappe.db.get_value("Customer", customer, "alt_tax_type");
		if (frm.__alt_vat_customer !== customer) return;
		frm.__alt_local = message?.alt_tax_type === "Local";
		// VAT picked first, then an Indian customer
		if (frm.__alt_local && !frm.doc.docstatus && (frm.doc.taxes_and_charges || "").startsWith(VAT)) {
			frappe.show_alert(
				{ message: __("{0} is a Local customer: choose a GST template instead of {1}.", [frappe.utils.escape_html(customer), VAT]), indicator: "orange" },
				10
			);
		}
	};

	const set_query = (frm) =>
		frm.set_query("taxes_and_charges", () => {
			const filters = [["company", "=", frm.doc.company || ""], ["docstatus", "!=", 2], ["disabled", "=", 0]];
			if (frm.__alt_local && frm.doc.gst_category !== "Overseas") filters.push(["title", "!=", VAT]);
			return { filters };
		});

	for (const doctype of ["Quotation", "Sales Order", "Delivery Note", "Sales Invoice"]) {
		frappe.ui.form.on(doctype, {
			// after ERPNext's own, which is set in its onload / setup
			refresh(frm) {
				set_query(frm);
				load(frm);
			},
			customer: load,
			party_name: load,
		});
	}
})();
