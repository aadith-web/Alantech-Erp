frappe.listview_settings["Uniform Deduction"] = {
	get_indicator(doc) {
		const colors = { "Pending Confirmation": "orange", Confirmed: "green", Skipped: "gray", Cancelled: "red" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
