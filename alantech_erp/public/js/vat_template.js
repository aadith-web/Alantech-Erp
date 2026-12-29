// Sales Taxes and Charges Template on the sales documents: "VAT 5%" (setup/vat_template.py) is offered for
// customers outside India (Customer classification / GST Category Overseas) only. It is never filled by itself.
(() => {
	const VAT = "VAT 5%";
	const customer_of = (frm) =>
		frm.doc.customer || (frm.doc.quotation_to === "Customer" ? frm.doc.party_name : null) || "";

	const load = async (frm) => {
		const customer = customer_of(frm);
		if (frm.__alt_vat_customer === customer) return;
		frm.__alt_vat_customer = customer;
		frm.__alt_overseas = false;
		if (!customer) return;
		const { message } = await frappe.db.get_value("Customer", customer, "alt_tax_type");
		if (frm.__alt_vat_customer === customer) frm.__alt_overseas = message?.alt_tax_type === "Overseas";
	};

	const set_query = (frm) =>
		frm.set_query("taxes_and_charges", () => {
			const filters = [["company", "=", frm.doc.company || ""], ["docstatus", "!=", 2], ["disabled", "=", 0]];
			if (!frm.__alt_overseas && frm.doc.gst_category !== "Overseas") filters.push(["title", "!=", VAT]);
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
