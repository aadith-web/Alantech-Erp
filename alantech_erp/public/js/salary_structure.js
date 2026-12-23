// Salary Structure: the rows of HRMS's "Actions" group (Preview Salary Slip, on a submitted
// structure) are in Bulk Actions, and there is no separate Actions button, as on Salary Structure
// Assignment (salary_structure_assignment.js). HRMS adds them on refresh as before (same checks and
// handlers); only the menu they are in changes. For administrators bulk_menus.js adds Menus as the
// last row of the same Bulk Actions.
frappe.ui.form.on("Salary Structure", {
	refresh(frm) {
		const page = frm.page;
		const from = __("Actions");
		const to = __("Bulk Actions");

		const $actions = page.get_inner_group_button(from);
		const $rows = $actions.find(".dropdown-menu").children();
		if (!$rows.length) return;

		const $bulk = page.get_or_add_inner_group_button(to);
		$bulk.find(".dropdown-menu").append($rows); // moved, not copied: the click handlers stay
		$bulk.prependTo(page.inner_toolbar); // first, as on the other forms
		page.destroy_group_dropdowns($actions);
		$actions.remove();

		// small screens: the "..." menu repeats the toolbar's groups as submenus
		page.menu.children("li").each((_, li) => {
			const submenu = $(li).data("menu_submenu");
			if (submenu?.group === from) $(li).data("menu_submenu", { ...submenu, group: to });
		});
	},
});
