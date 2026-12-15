// Bulk Actions > Menus: the page's "..." menu (Email, Reload, Duplicate, Customize...) as a submenu, for
// administrators only (System Manager role, which the Administrator user always has).
// * Where: saved documents (Edit / Details pages) and the List View. Not on new records, so not in the
//   New Record drawer (form_drawer.js), and not on Report, Kanban and other views.
// * A page with its own Bulk Actions (Employee form and list) gets Menus as the last row of it. Other
//   pages have none: one with only Menus is added after their buttons, and it gives way if the page
//   adds its own later.
// * The rows are Frappe's, read from the page's "..." menu every time it opens: same labels, sections,
//   shortcuts, permissions and handlers. That menu itself is unchanged, for every user.
(() => {
	const LABEL = __("Bulk Actions");
	const OWN = "alt-bulk-menus";
	const pages = new WeakMap(); // page -> is Menus shown on it now?
	const extended = new WeakSet(); // the pages' own Bulk Actions dropdowns that have Menus

	const is_admin = () => frappe.user.has_role("System Manager");

	const menu_rows = (page) => {
		if (!is_admin() || !pages.get(page)?.() || page.menu_btn_group.hasClass("hide")) return [];
		// on small screens the "..." menu also repeats the toolbar's buttons: not those
		const own = page.menu.children("li").not(".user-action.hidden-xl");
		return page.build_dropdown_options({ children: () => own });
	};

	const menus_row = (page, extra) => {
		const submenu = menu_rows(page);
		return submenu.length ? [{ label: __("Menus"), submenu, ...extra }] : [];
	};

	// The toolbar of alantech_branding moves these groups around: look in the whole page
	const groups = (page, selector) =>
		$(page.wrapper).find(`.inner-group-button${selector}`).filter((_, el) => !el.closest("[data-at-ghost]"));

	const sync = (page) => {
		const $own = groups(page, `.${OWN}`);
		const dropdown = groups(page, `[data-label="${encodeURIComponent(LABEL)}"]`)
			.filter((_, el) => !el.classList.contains("hide"))
			.data("es_dropdown");

		if (dropdown && !extended.has(dropdown)) {
			extended.add(dropdown);
			const options = dropdown.options;
			dropdown.set_options(() => {
				const rows = typeof options === "function" ? options() : options;
				return Array.isArray(rows) ? [...rows, ...menus_row(page)] : rows;
			});
		}
		if (dropdown || !menu_rows(page).length) {
			if ($own.length) {
				page.destroy_group_dropdowns($own);
				$own.remove();
			}
			return;
		}
		if ($own.length) return;

		// Frappe's group button markup, so clear_inner_toolbar tears it down too. Its data-label is not
		// "Bulk Actions": add_inner_button(..., "Bulk Actions") must make its own group, not use this one.
		const $group = $(`<div class="inner-group-button ${OWN}" data-label="${OWN}"></div>`);
		const $btn = frappe.ui
			.button({ label: LABEL, icon_right: "chevrons-up-down", css_class: "ellipsis" })
			.appendTo($group);
		$group.data(
			"es_dropdown",
			new frappe.ui.Dropdown({ trigger: $btn, align: "end", options: () => menus_row(page, { icon: "list" }) })
		);
		page.custom_actions.removeClass("hide").append($group);
	};

	const setup = (page, is_shown) => {
		if (!page?.custom_actions?.length || !is_admin()) return;
		if (!pages.has(page)) {
			// groups come and go on refresh and after server checks
			new MutationObserver(() => sync(page)).observe(page.custom_actions[0], {
				childList: true,
				subtree: true,
				attributes: true,
				attributeFilter: ["class"],
			});
		}
		pages.set(page, is_shown);
		sync(page);
	};

	$(document).on("form-refresh", (e, frm) => setup(frm?.page, () => !frm.is_new()));

	$(document).on("app_ready", () => {
		const proto = frappe.views?.ListView?.prototype;
		if (!proto) return;
		const set_menu_items = proto.set_menu_items;
		proto.set_menu_items = function (...args) {
			const result = set_menu_items.apply(this, args);
			if (this.view_name === "List") setup(this.page, () => true);
			return result;
		};
	});
})();
