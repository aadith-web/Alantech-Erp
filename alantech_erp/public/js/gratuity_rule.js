// Gratuity Rule: Disable sits beside the Name box in the first section (fixtures: custom field
// alt_name_column + "Gratuity Rule-main-field_order"). Once the rule is saved Frappe hides the Name
// box, which would leave an empty half column; that column is hidden so Disable takes the row.
// Loaded through doctype_js in hooks.py.
frappe.ui.form.on("Gratuity Rule", {
	refresh(frm) {
		const name_box = frm.fields_dict.__newname?.wrapper;
		const column = (frm.layout?.fields_list || []).find(
			(f) => f.df?.fieldtype === "Column Break" && name_box && f.wrapper?.[0]?.contains(name_box)
		);
		if (!column) return;
		// on the column's own df, so Frappe's later column refreshes keep it
		column.df.hidden = frm.is_new() ? 0 : 1;
		column.refresh();
	},
});
