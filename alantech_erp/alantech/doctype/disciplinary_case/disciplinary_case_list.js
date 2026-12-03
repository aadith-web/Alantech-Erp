// Disciplinary Case list: colour the status (ClickUp 14yr2e58rwt).
frappe.listview_settings["Disciplinary Case"] = {
	add_fields: ["status"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const colors = {
			Open: "blue",
			"Under Investigation": "orange",
			Suspended: "red",
			"Committee Hearing": "purple",
			"Decision Pending Approval": "yellow",
			"Pending HR Approval": "yellow",
			Approved: "green",
			"Action Applied": "green",
			Closed: "gray",
			Appealed: "red",
		};
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
