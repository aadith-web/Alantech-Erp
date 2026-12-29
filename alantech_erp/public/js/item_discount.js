// Discount per item row (Discount (%) or Discount Amount) for a rate typed by hand.
// ERPNext takes the discount off the Price List Rate. An item without one lost its discount on save,
// or got the rate 0. Here the typed rate becomes the Price List Rate as soon as a discount is
// entered; ERPNext then calculates the rate, amount, taxes and totals as for any other item.
// A discount typed before the price is kept until the price comes: ERPNext clears it without a word.
// These handlers run before ERPNext's own (form controllers run last). Column: setup/item_discount.py.
(() => {
	const TABLES = [
		"Quotation Item",
		"Sales Order Item",
		"Sales Invoice Item",
		"Delivery Note Item",
		"POS Invoice Item",
		"Supplier Quotation Item",
		"Purchase Order Item",
		"Purchase Receipt Item",
		"Purchase Invoice Item",
	];

	function prepare(frm, row, field) {
		if (!flt(row[field])) return;
		if (!flt(row.price_list_rate) && !flt(row.blanket_order_rate) && flt(row.rate)) {
			row.price_list_rate = flt(row.rate);
			row.base_price_list_rate = flt(row.rate) * (flt(frm.doc.conversion_rate) || 1);
			frm.refresh_field(row.parentfield);
		}
		const price = flt(row.rate_with_margin) || flt(row.price_list_rate);
		if (!price && !flt(row.blanket_order_rate)) {
			const value = field === "discount_percentage" ? Math.min(flt(row[field]), 100) : flt(row[field]);
			row.__alt_discount = { field, value };
			row[field] = 0; // the buying documents would take it off a price of 0
			after(row, () => {
				row[field] = value; // shown while it waits
				frm.refresh_field(row.parentfield);
			});
			return;
		}
		delete row.__alt_discount;
		const limit = field === "discount_percentage" ? 100 : price;
		if (limit && flt(row[field]) > limit) {
			row[field] = 0;
			frappe.show_alert({
				message: __("Row {0}: the discount cannot be more than the price of the item.", [row.idx]),
				indicator: "red",
			});
		}
	}

	// once ERPNext's own handler of this change has run
	const after = (row, fn) => setTimeout(() => locals[row.doctype]?.[row.name] === row && fn(), 100);

	// the price came after the discount: typed as the rate or the list price
	function price_set(frm, row, field) {
		const waiting = row?.__alt_discount;
		if (!waiting || flt(row[field]) <= 0) return;
		delete row.__alt_discount;
		const price = flt(row[field]);
		after(row, () => {
			row.price_list_rate = price;
			row.base_price_list_rate = price * (flt(frm.doc.conversion_rate) || 1);
			row[waiting.field] = 0; // so that setting it again counts as a change
			frappe.model.set_value(row.doctype, row.name, waiting.field, waiting.value);
		});
	}

	TABLES.forEach((doctype) =>
		frappe.ui.form.on(doctype, {
			discount_percentage: (frm, cdt, cdn) => prepare(frm, locals[cdt][cdn], "discount_percentage"),
			discount_amount: (frm, cdt, cdn) => {
				if (locals[cdt]?.[cdn]) prepare(frm, locals[cdt][cdn], "discount_amount");
			},
			rate: (frm, cdt, cdn) => price_set(frm, locals[cdt][cdn], "rate"),
			price_list_rate: (frm, cdt, cdn) => price_set(frm, locals[cdt][cdn], "price_list_rate"),
		})
	);
})();
