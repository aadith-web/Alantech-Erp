// Salary Structure Assignment: the rows of HRMS's "Actions" group (See CTC Break-up, Preview Salary
// Slip) are in Bulk Actions, and there is no separate Actions button. HRMS adds them on refresh as
// before (same status checks and handlers); only the menu they are in changes. For administrators
// bulk_menus.js adds Menus as the last row of the same Bulk Actions.
frappe.ui.form.on("Salary Structure Assignment", {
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
// Salary Structure Assignment: Income Tax Slab in force on the From Date, shown as soon as the date is set
// (setup/income_tax_slab.py does the same on save). A slab picked by hand is kept; only one filled here,
// or by an earlier save, follows a changed From Date.
frappe.ui.form.on("Salary Structure Assignment", {
	refresh(frm) {
		// is the saved draft's slab the automatic one? then it may follow the date
		frm.alt_auto_slab = undefined;
		if (frm.is_new() || frm.doc.docstatus !== 0 || !frm.doc.income_tax_slab) return;
		const { name, income_tax_slab } = frm.doc;
		alt_slab_for(frm).then((slab) => {
			if (frm.doc.name === name && slab === income_tax_slab) frm.alt_auto_slab = slab;
		});
	},
	from_date: (frm) => alt_fill_slab(frm),
	company: (frm) => alt_fill_slab(frm),
	currency: (frm) => alt_fill_slab(frm),
	salary_structure: (frm) => alt_fill_slab(frm),
});

function alt_slab_for(frm) {
	const { from_date, company, currency } = frm.doc;
	return frappe.xcall("alantech_erp.setup.income_tax_slab.get_slab_for_popup", { from_date, company, currency });
}

function alt_fill_slab(frm) {
	const { from_date, company, currency, income_tax_slab } = frm.doc;
	if (frm.doc.docstatus !== 0 || !from_date || !company || !currency) return;
	if (income_tax_slab && income_tax_slab !== frm.alt_auto_slab) return; // picked by hand
	alt_slab_for(frm).then((slab) => {
		const now = frm.doc;
		if (now.from_date !== from_date || now.company !== company || now.currency !== currency) return; // changed meanwhile
		if ((now.income_tax_slab || "") !== (income_tax_slab || "")) return;
		frm.alt_auto_slab = slab || undefined;
		if ((now.income_tax_slab || "") !== (slab || "")) frm.set_value("income_tax_slab", slab || "");
		if (!slab) {
			frappe.show_alert(
				{
					message: __("No Income Tax Slab applies on {0}. Create one, or select a slab.", [
						frappe.datetime.str_to_user(from_date),
					]),
					indicator: "orange",
				},
				7
			);
		}
	});
}
