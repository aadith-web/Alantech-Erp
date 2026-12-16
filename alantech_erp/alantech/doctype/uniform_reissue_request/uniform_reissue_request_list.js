frappe.listview_settings["Uniform Reissue Request"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		const colors = { Draft: "gray", Pending: "orange", Approved: "blue", Rejected: "red", Issued: "green" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};

// Row menu (list_actions.js): "Issue Uniform" on an Approved request, the same action and the same
// rule as the form's button (uniform_reissue_request.js). The server checks the status and stock again.
(window.alt_list_row_hooks ||= {})["Uniform Reissue Request"] = (items, { name, row }) => {
	if (row.status !== "Approved" || !frappe.model.can_create("Employee Uniform Issue")) return items;
	const issue = {
		label: __("Issue Uniform"),
		action: () => frappe.model.open_mapped_doc({
			method: "alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request.make_uniform_issue",
			source_name: name,
		}),
	};
	// above Delete, which stays last
	const at = items.findIndex((item) => item.css_class === "alt-row-delete");
	return at < 0 ? [...items, issue] : [...items.slice(0, at), issue, ...items.slice(at)];
};
