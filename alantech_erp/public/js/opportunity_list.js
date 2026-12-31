// The columns of the Deal list until someone picks others (Columns menu / List Settings, a saved layout): only
// fields that show on the Deal form (the ID is under the Deal Name). A field hidden on the form later is left out here too.
// Loaded through doctype_list_js in hooks.py; setup/deal_list_columns.py ticks the same fields In List View.
(() => {
	const DOCTYPE = "Opportunity";
	const settings = (frappe.listview_settings[DOCTYPE] = frappe.listview_settings[DOCTYPE] || {});
	// as wide as their values, the list scrolls sideways (alantech_branding listGrid.js)
	settings.alt_fit_columns = false;
	// the amounts are in the Deal's currency
	settings.add_fields = [...new Set([...(settings.add_fields || []), "currency"])];

	const proto = frappe.views?.ListView?.prototype;
	if (!proto || proto.__alt_deal_default_columns) return;
	proto.__alt_deal_default_columns = true;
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
		const subject = field("title", __("Deal Name"), "Subject") || this.columns.find((col) => col.type === "Subject");
		this.columns = [
			subject,
			...this.columns.filter((col) => col.type === "Tag"),
			field("party_name", __("Customer")),
			field("opportunity_amount"),
			field("expected_closing"),
			field("sales_stage"),
			field("probability"),
			field("alt_expected_revenue"),
			field("alt_pipeline"),
			field("opportunity_type"),
			field("utm_source"),
			field("opportunity_owner"),
			field("status") && { type: "Status" },
		].filter(Boolean);
		await this.ensure_column_fields_fetched();
		return out;
	};
})();
