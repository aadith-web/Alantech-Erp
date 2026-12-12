// Employee Self Service > My Team: the Department Manager Dashboard for employees with team members
// reporting to them. The page is drawn by alantech_branding (TeamDashboard.vue, mounted through
// window.alantech_mount_page); data: alantech_erp.employee_self_service.team_dashboard.get_team_dashboard.
frappe.pages["my-team"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My Team"), single_column: true });
	$(page.wrapper).find(".page-head").addClass("hide");
	wrapper.alt_team_root = $('<div class="alt-team-root"></div>').appendTo(page.main)[0];
};

frappe.pages["my-team"].on_page_show = function (wrapper) {
	const root = wrapper.alt_team_root;
	if (!root) return;
	if (window.alantech_mount_page) {
		window.alantech_mount_page("my-team", root);
	} else {
		root.innerHTML = `<div class="text-muted" style="padding:40px;text-align:center">${__("The My Team dashboard needs the Alantech Branding app.")}</div>`;
	}
};
