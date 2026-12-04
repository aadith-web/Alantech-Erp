// Employee Hub links (/desk/alantech-branding/employee-hub/<employee>) open the Employee form when
// the Employee Hub page is not available: alantech_branding without that page, or a user without
// an HR role (the page is for HR only). Otherwise such a link, or a reload on it, showed
// "Page alantech-branding not found". Runs before the page is requested from the server; the
// history entry is replaced, so Back does not return to the dead link.
(function alt_employee_hub_fallback() {
	const pageview = frappe.views && frappe.views.pageview;
	if (!pageview || pageview.__alt_hub_fallback) return;
	const show = pageview.show;

	pageview.show = function (name) {
		const route = frappe.get_route ? frappe.get_route() : [];
		const hub_link = name === "alantech-branding" && route[1] === "employee-hub";
		if (hub_link && !(frappe.boot.page_info || {})["employee-hub"]) {
			frappe.route_flags.replace_route = true;
			if (route[2]) frappe.set_route("Form", "Employee", route[2]);
			else frappe.set_route("List", "Employee");
			return;
		}
		return show.apply(this, arguments);
	};
	pageview.__alt_hub_fallback = true;
})();
