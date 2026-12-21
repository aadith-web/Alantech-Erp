// Company Policy list: "Bulk Upload" (HR). Pick the category, effective date, status and audience once,
// then choose many policy files: each uploaded file becomes one Company Policy titled after its file name
// (server: company_policy.create_from_upload). Policy Code and Version are generated as for any policy.
frappe.listview_settings["Company Policy"] = Object.assign(frappe.listview_settings["Company Policy"] || {}, {
	onload(lv) {
		if (!frappe.model.can_create("Company Policy")) return;
		lv.page.add_inner_button(__("Bulk Upload"), () => open_bulk_upload(lv));
	},
});

function open_bulk_upload(lv) {
	const dialog = new frappe.ui.Dialog({
		title: __("Bulk Upload Company Policies"),
		fields: [
			{
				fieldtype: "Link",
				fieldname: "category",
				label: __("Category"),
				options: "Policy Category",
				reqd: 1,
				get_query: () => ({ filters: { enabled: 1 } }),
			},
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
		],
		primary_action_label: __("Choose Files"),
		primary_action(values) {
			if (!values.category || !values.effective_date) return;
			dialog.hide();
			upload_files(lv, values);
		},
	});
	dialog.show();
}

function upload_files(lv, values) {
	const refresh = frappe.utils.debounce(() => lv.refresh(), 800);

	new frappe.ui.FileUploader({
		dialog_title: __("Upload policy files"),
		upload_notes: __("Each file becomes one policy, titled after its file name. PDF or Word documents."),
		allow_multiple: true,
		allow_toggle_private: false,
		disable_file_browser: true,
		restrictions: { allowed_file_types: [".pdf", ".doc", ".docx"], max_number_of_files: 50 },
		on_success(file_doc) {
			frappe
				.call({
					method: "alantech_erp.alantech.doctype.company_policy.company_policy.create_from_upload",
					args: {
						file_url: file_doc.file_url,
						category: values.category,
						effective_date: values.effective_date,
						status: values.status,
						applies_to_all: values.applies_to_all,
					},
				})
				.then((r) => {
					frappe.show_alert({ message: __("Created {0}", [r.message]), indicator: "green" });
					refresh();
				})
				.catch(() => {}); // frappe.call already shows the server's message for this file
		},
	});
}
