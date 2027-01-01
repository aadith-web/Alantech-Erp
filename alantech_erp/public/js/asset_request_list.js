// Asset Request list: what became of the request (Open, Approved, Rejected), not Draft / Submitted, which said the
// same for an approved and a rejected one. Asset Pending: approved, but no asset was free to give yet
// (setup/asset_request_issue.py, Give Asset on the request).
frappe.listview_settings["Asset Request"] = {
	...frappe.listview_settings["Asset Request"],
	add_fields: ["status", "request_type", "alt_issue_asset", "docstatus"],
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	get_indicator(doc) {
		if (cint(doc.docstatus) === 2 || doc.status === "Cancelled") return [__("Cancelled"), "gray", "docstatus,=,2"];
		if (cint(doc.docstatus) === 0 && doc.status !== "Open") {
			return [__("{0}, Not Submitted", [__(doc.status)]), "orange", `status,=,${doc.status}|docstatus,=,0`];
		}
		if (cint(doc.docstatus) === 0) return [__("Open"), "orange", "docstatus,=,0"];
		if (doc.status === "Rejected") return [__("Rejected"), "red", "status,=,Rejected"];
		if (doc.request_type === "Issue" && !doc.alt_issue_asset) {
			return [__("Asset Pending"), "blue", "status,=,Approved|request_type,=,Issue|alt_issue_asset,is,not set|docstatus,=,1"];
		}
		return [__("Approved"), "green", "status,=,Approved|docstatus,=,1"];
	},
};
