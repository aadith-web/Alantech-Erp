// Footer total for Quantity columns in child tables. Any table on a form with a Quantity column (fieldname qty or
// quantity, or label Quantity; Float or Int) shows "Total Quantity: <sum>" under the rows. It updates as rows are
// edited, added or removed. Display only: nothing is saved.
(function initAlantechQuantityTotal() {
	if (window.__alantechQuantityTotal) return;
	window.__alantechQuantityTotal = true;

	const QTY_FIELDNAMES = ["qty", "quantity"];
	const QTY_FIELDTYPES = ["Float", "Int"];
	const CLASS = "alt-qty-total";

	const is_quantity = (df) =>
		QTY_FIELDTYPES.includes(df.fieldtype) &&
		(QTY_FIELDNAMES.includes(df.fieldname) || (df.label || "").trim().toLowerCase() === "quantity");

	function draw(frm, grid) {
		const wrapper = grid.wrapper;
		if (!wrapper || !wrapper.length) return;
		wrapper.find(`.${CLASS}`).remove();

		// grid_row_views.js already shows "Total Quantity" under these tables: do not add a second one
		if (wrapper.hasClass("alt-rv-table") || wrapper.find(".alt-rv-totals").length) return;

		const qty_fields = (grid.docfields || []).filter(is_quantity);
		if (!qty_fields.length) return;

		const rows = (frm.doc && frm.doc[grid.df.fieldname]) || [];
		if (!rows.length) return;

		const $footer = $(`<div class="${CLASS}"></div>`);
		qty_fields.forEach((df) => {
			const total = rows.reduce((sum, row) => sum + (Number(row[df.fieldname]) || 0), 0);
			// frappe.format returns HTML (a right-aligned div): format the number as plain text instead
			const shown = format_number(total, null, df.fieldtype === "Int" ? 0 : df.precision || null);
			$footer.append(
				`<span class="alt-qty-total__item">${frappe.utils.escape_html(
					__("Total {0}", [df.label || df.fieldname])
				)}: <b>${frappe.utils.escape_html(shown)}</b></span>`
			);
		});
		wrapper.find(".form-grid").after($footer);
	}

	function draw_all(frm) {
		if (!frm || !frm.fields_dict) return;
		Object.values(frm.fields_dict).forEach((f) => {
			if (f.df && f.df.fieldtype === "Table" && f.grid) draw(frm, f.grid);
		});
	}

	function on_form_page() {
		return frappe.get_route()[0] === "Form" && window.cur_frm;
	}

	// Frappe broadcasts this after every form refresh (form.js)
	// and again shortly after, once grid_row_views.js has marked its tables (they then keep only its total)
	$(document).on("form-refresh", (event, frm) => {
		draw_all(frm);
		setTimeout(() => draw_all(frm), 300);
	});

	// Row edits, adds and deletes do not refresh the form: redraw after the change has been applied
	const later = () => {
		setTimeout(() => {
			if (on_form_page()) draw_all(window.cur_frm);
		}, 80);
	};
	$(document).on("change", ".form-grid input, .form-grid select, .form-grid textarea", later);
	$(document).on("click", ".form-grid, .grid-footer", later);
	$(document).on("page-change", later);
})();
