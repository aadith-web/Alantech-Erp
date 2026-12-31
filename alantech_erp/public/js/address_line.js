// The address of a picked customer or supplier (Billing Address Details...) as one compact line: "Souparnika, Kannur,
// Kerala 670001, India". Frappe shows it in a box with a line for each part, twice, which pushes the form apart.
// Only how it is shown: the stored text, prints and emails keep their lines. Styles: alantech_desk.css ".alt-address-line".
(() => {
	const FIELDS = ["address_display", "shipping_address", "company_address_display", "billing_address_display", "shipping_address_display", "dispatch_address"];
	const DOCTYPES = [
		"Quotation", "Sales Order", "Delivery Note", "Sales Invoice",
		"Supplier Quotation", "Purchase Order", "Purchase Receipt", "Purchase Invoice",
	];

	const one_line = (html) => {
		// parsed in an inert document: nothing in the value runs or loads
		const doc = new DOMParser().parseFromString(String(html || "").replace(/<br\s*\/?>|<\/(p|div)>/gi, "\n"), "text/html");
		return doc.body.textContent.split("\n").map((part) => part.trim().replace(/,$/, "")).filter(Boolean).join(", ");
	};

	const show = (control) => {
		const area = control.disp_area && $(control.disp_area)[0];
		if (!area) return;
		const text = one_line(control.get_model_value?.() ?? control.value);
		if (area.textContent !== text || area.children.length) area.textContent = text;
	};

	const refresh = (frm) => {
		for (const field of FIELDS) {
			const control = frm.fields_dict[field];
			if (!control || !(control.df.read_only || frm.doc.docstatus)) continue;
			// a Link on some forms (shipping_address of a purchase)
			if (!["Text Editor", "Small Text", "Text"].includes(control.df.fieldtype)) continue;
			control.$wrapper.addClass("alt-address-line");
			if (!control.__alt_line) {
				control.__alt_line = true;
				const set = control.set_disp_area;
				control.set_disp_area = function (...args) {
					const out = set?.apply(this, args);
					show(this);
					return out;
				};
			}
			show(control);
		}
	};
	DOCTYPES.forEach((doctype) => frappe.ui.form.on(doctype, { refresh }));
})();
