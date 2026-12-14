// Employee Uniform Issue list: a way to the reissue requests (ClickUp 14yr2e590xt)
frappe.listview_settings["Employee Uniform Issue"] = {
	add_fields: ["source"],
	onload(listview) {
		if (frappe.model.can_read("Uniform Reissue Request")) {
			listview.page.add_inner_button(__("Reissue Requests"), () => frappe.set_route("List", "Uniform Reissue Request"));
		}
	},
};
