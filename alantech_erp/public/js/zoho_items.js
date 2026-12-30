// Item tables of every transaction as in Zoho CRM:
//   item description as a text box under the Product Name in the drawer's table (drawer_table_cards.js), not a
//   column of its own. On a saved form it is there too (alantech_branding form_card.js; its lines and the columns: css/alantech_desk.css)
// Quotation, Sales Order, Deal:
//   Exchange Rate always shown, 1 and locked for the company's own currency (ERPNext hides it then)
(() => {
	if (window.__alt_zoho_items) return;
	window.__alt_zoho_items = true;

	// ERPNext stores the description as HTML
	const plain = (html) => {
		const text = String(html ?? "");
		if (!/<[a-z!/]/i.test(text)) return text.trim();
		const el = document.createElement("div");
		el.innerHTML = frappe.dom.remove_script_and_style(text.replace(/<br\s*\/?>|<\/(p|div|li|h\d|tr)>/gi, "$&\n"));
		return el.textContent.replace(/\n\s*\n+/g, "\n").trim();
	};
	// the child DocTypes with an item and its description: Quotation Item, Sales Invoice Item, Purchase Order Item ...
	frappe.ui.form.alt_card_text = (doctype) => {
		const item = frappe.meta.get_docfield(doctype, "item_code");
		return item?.options === "Item" && frappe.meta.get_docfield(doctype, "description") ? ["description"] : [];
	};
	frappe.ui.form.alt_plain_text = plain;

	function show_exchange_rate(frm) {
		if (!frm.fields_dict.conversion_rate) return;
		const own = frm.doc.currency && frm.doc.currency === frappe.get_doc(":Company", frm.doc.company)?.default_currency;
		frm.toggle_display("conversion_rate", true);
		if (own) frm.set_df_property("conversion_rate", "read_only", 1);
		if (own) frm.set_df_property("conversion_rate", "description", "");
	}

	for (const doctype of ["Quotation", "Sales Order", "Opportunity"]) {
		frappe.ui.form.on(doctype, {
			setup(frm) {
				const labels = frm.cscript.set_dynamic_labels;
				if (!labels || labels.__alt) return;
				frm.cscript.set_dynamic_labels = function (...args) {
					const out = labels.apply(this, args);
					show_exchange_rate(frm);
					return out;
				};
				frm.cscript.set_dynamic_labels.__alt = true;
			},
			refresh: (frm) => setTimeout(() => show_exchange_rate(frm), 0),
			currency: (frm) => setTimeout(() => show_exchange_rate(frm), 300),
		});
	}
})();
