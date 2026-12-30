// User form: one Bulk Actions dropdown in place of Frappe's toolbar buttons "Permissions" (group),
// "Password" (group), "Create User Email" and "Impersonate". Frappe's code that adds them is unchanged
// (same permission checks and handlers): their toolbar entries are only hidden, and the menu is built
// from them every time it opens, so buttons added later (Reset LDAP Password, after a server check)
// show without a refresh. Groups are submenus; single buttons are plain rows. For administrators
// bulk_menus.js adds Menus as the last row of the same Bulk Actions.
const alt_user_bulk_actions = {
	LABEL: __("Bulk Actions"),
	GROUPS: [__("Permissions"), __("Password")],
	BUTTONS: [__("Create User Email"), __("Impersonate")],

	setup(frm) {
		const page = frm.page;
		if (!page || !page.inner_toolbar) return;
		if (!page.__alt_user_bulk_observer) {
			// buttons come and go on every refresh and after server checks: follow the toolbar
			page.__alt_user_bulk_observer = new MutationObserver(() => this.sync(frm));
			page.__alt_user_bulk_observer.observe(page.inner_toolbar[0], { childList: true, subtree: true });
		}
		this.sync(frm);
	},

	group(page, label) {
		return page.inner_toolbar.children(`.inner-group-button[data-label="${encodeURIComponent(label)}"]`);
	},

	button(page, label) {
		return page.inner_toolbar.children(`button[data-label="${encodeURIComponent(label)}"]`);
	},

	// rows of a hidden group, as its own dropdown would show them (clicking runs its handlers)
	submenu(page, $group) {
		if (!$group.length) return [];
		return page.build_inner_group_options($group.children(".dropdown-menu"));
	},

	options(frm) {
		const page = frm.page;
		const items = [];
		this.GROUPS.forEach((label) => {
			const rows = this.submenu(page, this.group(page, label));
			if (rows.length) items.push({ label, submenu: rows });
		});
		this.BUTTONS.forEach((label) => {
			const $btn = this.button(page, label);
			if ($btn.length) items.push({ label, onclick: () => $btn.trigger("click") });
		});
		return items;
	},

	sync(frm) {
		const page = frm.page;
		const sources = [
			...this.GROUPS.map((label) => this.group(page, label)),
			...this.BUTTONS.map((label) => this.button(page, label)),
		].filter(($el) => $el.length);
		sources.forEach(($el) => {
			if (!$el.hasClass("alt-bulk-source")) $el.addClass("alt-bulk-source").css("display", "none");
		});

		let $bulk = page.inner_toolbar.children(".alt-user-bulk-actions");
		if (!sources.length) {
			if (!$bulk.hasClass("hide")) $bulk.addClass("hide");
			return;
		}
		if (!$bulk.length) {
			// same markup as Frappe's group buttons, so clear_inner_toolbar tears it down too
			$bulk = $(
				`<div class="inner-group-button alt-user-bulk-actions" data-label="${encodeURIComponent(this.LABEL)}"></div>`
			);
			const $btn = frappe.ui
				.button({ label: this.LABEL, icon_right: "chevrons-up-down", css_class: "ellipsis" })
				.appendTo($bulk);
			$bulk.data("es_dropdown", new frappe.ui.Dropdown({ trigger: $btn, options: () => this.options(frm) }));
			$bulk.prependTo(page.inner_toolbar); // first, as on the other forms
		}
		if ($bulk.hasClass("hide")) $bulk.removeClass("hide");
	},
};

frappe.ui.form.on("User", {
	refresh(frm) {
		alt_user_bulk_actions.setup(frm);
	},
});

// Hide the Settings and Connections tabs for all users (screen only, permissions unchanged)
frappe.ui.form.on("User", {
	refresh(frm) {
		const hide = () => (frm.layout.tabs || [])
			.filter((tab) => ["Settings", "Connections"].includes(tab.df.label))
			.forEach((tab) => tab.toggle(false));

		hide();
		setTimeout(hide, 500);
	},
});
