// Taxable Salary Slabs > Condition: one short expression, but Frappe draws every Code field 300px
// high. Here it is 3 lines, growing with the text up to 10, then it scrolls. Set on the child
// DocType's field (and on the copies Frappe already made for the rows of a new slab), so it holds in the drawer's cards (drawer_table_cards.js) and in the row editor
// of a saved slab alike.
// Loaded through doctype_js in hooks.py.
frappe.ui.form.on("Income Tax Slab", {
	setup() {
		const child = "Taxable Salary Slab";
		[frappe.meta.docfield_map[child], ...Object.values(frappe.meta.docfield_copy[child] || {})].forEach((fields) => {
			if (fields?.condition) Object.assign(fields.condition, { min_lines: 3, max_lines: 10 });
		});
	},
});
