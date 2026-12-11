// Role list: enabled roles by default; the default roles the designations replace are disabled
// (setup/designation_roles.py DISABLED_ROLES, ClickUp 14yr2e5942j). Clear the filter to see them.
frappe.listview_settings["Role"] = Object.assign(frappe.listview_settings["Role"] || {}, {
	filters: [["disabled", "=", 0]],
});
