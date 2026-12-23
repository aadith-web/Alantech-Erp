// Discount per item row (Discount (%) or Discount Amount) for a rate typed by hand.
// ERPNext takes the discount off the Price List Rate. An item without one lost its discount on save,
// or got the rate 0. Here the typed rate becomes the Price List Rate as soon as a discount is
// entered; ERPNext then calculates the rate, amount, taxes and totals as for any other item.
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
		const limit = field === "discount_percentage" ? 100 : price;
		if (limit && flt(row[field]) > limit) {
			row[field] = 0;
			frappe.show_alert({
				message: __("Row {0}: the discount cannot be more than the price of the item.", [row.idx]),
				indicator: "red",
			});
		}
	}

	TABLES.forEach((doctype) =>
		frappe.ui.form.on(doctype, {
			discount_percentage: (frm, cdt, cdn) => prepare(frm, locals[cdt][cdn], "discount_percentage"),
			discount_amount: (frm, cdt, cdn) => {
				if (locals[cdt]?.[cdn]) prepare(frm, locals[cdt][cdn], "discount_amount");
			},
		})
	);
})();
