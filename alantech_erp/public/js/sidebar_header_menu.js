// Sidebar header menu (the module name at the top of the sidebar, Frappe's SidebarHeader): no
// "Modules", "Edit Sidebar" or "Help" rows, for every user. Modules are opened from the desk home /
// app launcher; sidebars are arranged by the app's files, not per user. Whatever else the menu
// carries (Navbar Settings rows, "Apps") stays. When nothing is left the header shows no drop-down
// arrow and a click opens nothing.
(function () {
	const HIDDEN = new Set(["switch-module", "edit-sidebar", "help"]);

	const visible = (rows) =>
		(rows || []).filter((row) => row && !HIDDEN.has(row.name) && (!row.condition || row.condition()));

	function patch() {
		const Header = frappe.ui && frappe.ui.SidebarHeader;
		if (!Header) return setTimeout(patch, 50);
		const proto = Header.prototype;
		if (proto.__altMenu) return;
		proto.__altMenu = true;

		const menu_items = proto.menu_items;
		proto.menu_items = function () {
			return (menu_items.call(this) || [])
				.map((group) => ({ ...group, options: (group.options || []).filter((row) => !HIDDEN.has(row.name)) }))
				.filter((group) => group.options.length);
		};
		proto.alt_has_menu = function () {
			return this.menu_items().some((group) => visible(group.options).length);
		};

		// no rows: no arrow, and the click is swallowed before the dropdown opens an empty panel
		const sync = (header) => {
			const empty = !header.alt_has_menu();
			header.wrapper && header.wrapper.toggleClass("alt-no-menu", empty);
		};
		for (const name of ["make", "refresh"]) {
			const original = proto[name];
			proto[name] = function (...args) {
				const out = original.apply(this, args);
				try {
					sync(this);
				} catch (e) {
					console.error("Sidebar header menu", e);
				}
				return out;
			};
		}
		document.addEventListener(
			"click",
			(e) => {
				const header = e.target instanceof Element && e.target.closest(".sidebar-header.alt-no-menu");
				if (header) {
					e.stopPropagation();
					e.preventDefault();
				}
			},
			true
		);
		// a header made before this ran
		const current = frappe.app && frappe.app.sidebar && frappe.app.sidebar.sidebar_header;
		if (current) sync(current);
	}
	patch();
})();
