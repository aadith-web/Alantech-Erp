// Company Policy list: "Bulk Upload" (HR). A table in the dialog has one row per policy: pick its Category and attach
// its file. The effective date, status and audience are shared by all rows. Each row becomes one Company Policy
// titled after its file name (server: company_policy.create_from_upload). Policy Code and Version are generated
// as for any policy.
frappe.listview_settings["Company Policy"] = Object.assign(frappe.listview_settings["Company Policy"] || {}, {
	onload(lv) {
		if (!frappe.model.can_create("Company Policy")) return;
		lv.page.add_inner_button(__("Bulk Upload"), () => open_bulk_upload(lv));
	},
});

function open_bulk_upload(lv) {
	const dialog = new frappe.ui.Dialog({
		title: __("Bulk Upload Company Policies"),
		size: "large",
		fields: [
			{ fieldtype: "Date", fieldname: "effective_date", label: __("Effective Date"), reqd: 1 },
			{
				fieldtype: "Select",
				fieldname: "status",
				label: __("Status"),
				options: "Draft\nPublished",
				default: "Draft",
				reqd: 1,
			},
			{
				fieldtype: "Check",
				fieldname: "applies_to_all",
				label: __("Applies to All"),
				default: 1,
				description: __("Untick to set who the policies apply to later, on each policy."),
			},
			{
				fieldtype: "Table",
				fieldname: "policies",
				label: __("Policies"),
				reqd: 1,
				fields: [
					{
						fieldtype: "Link",
						fieldname: "category",
						label: __("Category"),
						options: "Policy Category",
						in_list_view: 1,
						reqd: 1,
						get_query: () => ({ filters: { enabled: 1 } }),
					},
					{
						fieldtype: "Attach",
						fieldname: "policy_file",
						label: __("Policy File"),
						in_list_view: 1,
						reqd: 1,
					},
				],
			},
		],
		primary_action_label: __("Create Policies"),
		async primary_action(values) {
			const rows = (values.policies || []).filter((r) => r.category || r.policy_file);
			if (!values.effective_date || !rows.length) return;
			if (rows.some((r) => !r.category || !r.policy_file)) {
				frappe.msgprint(__("Each row needs a Category and a Policy File."));
				return;
			}
			dialog.hide();
			await create_policies(lv, values, rows);
		},
	});
	dialog.show();
}

async function create_policies(lv, values, rows) {
	const created = [];
	const failed = [];

	for (const row of rows) {
		try {
			const r = await frappe.call({
				method: "alantech_erp.alantech.doctype.company_policy.company_policy.create_from_upload",
				args: {
					file_url: row.policy_file,
					category: row.category,
					effective_date: values.effective_date,
					status: values.status,
					applies_to_all: values.applies_to_all,
				},
			});
			created.push(r.message);
		} catch (e) {
			failed.push(decodeURIComponent(row.policy_file.split("/").pop())); // frappe.call shows the server's message
		}
	}

	const lines = [`<p><b>${__("Created")}: ${created.length}</b></p>`];
	if (failed.length) {
		lines.push(`<p><b>${__("Not created")}: ${failed.length}</b></p>`);
		lines.push(`<ul>${failed.map((f) => `<li>${frappe.utils.escape_html(f)}</li>`).join("")}</ul>`);
	}
	frappe.msgprint({
		title: __("Policies uploaded"),
		message: lines.join(""),
		indicator: failed.length ? "orange" : "green",
	});
	lv.refresh();
}
