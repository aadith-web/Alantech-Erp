// The columns of the Customer list until someone picks others (Columns menu / List Settings, a saved layout), as in the
// Lead list: Customer Name (its ID under it when that differs) · Status · Customer Classification · Territory ·
// Industry · Mobile No ·
// Email ID · Created On. Notes and Open Activities are for leads only.
// Loaded through doctype_list_js in hooks.py; setup/customer_list_columns.py ticks the same fields In List View.
(() => {
	const DOCTYPE = "Customer";
	const settings = (frappe.listview_settings[DOCTYPE] = frappe.listview_settings[DOCTYPE] || {});
	// as wide as their values, the list scrolls sideways (alantech_branding listGrid.js)
	settings.alt_fit_columns = false;

	const proto = frappe.views?.ListView?.prototype;
	if (!proto || proto.__alt_customer_default_columns) return;
	proto.__alt_customer_default_columns = true;
	const { setup_columns } = proto;

	proto.setup_columns = async function (fields_override = null) {
		const out = await setup_columns.call(this, fields_override);
		if (this.doctype !== DOCTYPE || this.view !== "List") return out;
		const layout = this.list_filter?.active_layout_name;
		if (fields_override?.length || this.list_view_settings?.fields || (layout && layout !== "default_layout")) return out;
		const field = (fieldname, label, type = "Field") => {
			const df = frappe.meta.get_docfield(DOCTYPE, fieldname);
			return df && !df.hidden && { type, df: { ...df, ...(label ? { label } : {}) } };
		};
		this.columns = [
			field("customer_name", __("Customer Name"), "Subject") || this.columns.find((col) => col.type === "Subject"),
			...this.columns.filter((col) => col.type === "Tag"),
			{ type: "Status" },
			field("alt_tax_type", __("Customer Classification")),
			field("territory"),
			field("industry"),
			field("mobile_no", __("Mobile No")),
			field("email_id", __("Email ID")),
			{ type: "Field", df: { fieldname: "creation", label: __("Created On"), fieldtype: "Date" } },
		].filter(Boolean);
		await this.ensure_column_fields_fetched();
		return out;
	};
})();
