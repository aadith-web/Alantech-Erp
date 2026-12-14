frappe.listview_settings["Uniform Reissue Request"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		const colors = { Draft: "gray", Pending: "orange", Approved: "blue", Rejected: "red", Issued: "green" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
