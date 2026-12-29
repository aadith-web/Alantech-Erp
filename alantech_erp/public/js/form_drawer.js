// New records open in a right-side drawer (3 fields per row) over the page they were opened from
// (usually the list), which stays visible, dimmed and frozen behind. Existing records open as the
// normal full page. Styles: public/css/alantech_desk.css ("Form drawer").
// * The drawer is the real Frappe form page (all form scripts, child tables, workflows work); only its
//   position changes. It is its own scroll container (the desk's html/body do not scroll), so
//   frappe.utils.scroll_to (jump to a missing mandatory field...) scrolls the drawer.
// * "Add <DocType>" from a list opens the drawer instead of Frappe's generic Quick Entry dialog.
//   DocTypes with their own quick entry controller keep their dialog, except those in DRAWER_FIRST
//   (Customer: the full form takes Mobile No / Email ID, GSTIN on the Tax tab, and asks for the
//   address after the first save, sales/customer.py). Quick entry from inside a form (Link "Create
//   a new ...") is unchanged, so a Customer made from a Quotation still uses its dialog
//   (customer_quick_entry.js).
// * The page behind keeps its look: it is clipped to the desk's scroll area and scrolled to where it
//   was, so its sticky header and tab strip stay put (shifting the page up by the scroll offset slid
//   the tabs over the content). alantech_branding moves its page header / toolbar into the drawer
//   and leaves a static copy here ([data-at-ghost]); it is removed on close.
// * The drawer's toolbar is one row: Bulk Actions, Save, Close. Bulk Actions is a dropdown in place of
//   every other button (Get Items From, Tools...). Those stay in the page, hidden, and the menu is
//   built from them every time it opens: button groups are submenus, a row clicks its button. So
//   permissions, handlers and buttons added later by form scripts work as before. Without any such
//   button, Bulk Actions is not shown. After Save the record is no longer new: it shows as the full
//   page, with its normal buttons.
//   Frappe's "..." menu is not listed: it is for saved records (bulk_menus.js).
// * Expand: an icon button at the left of the title. The drawer takes the whole screen; the same button
//   is then Restore, back to the side panel.
//   Only the panel's width changes (body.alt-drawer-full), the form is not drawn again. Every drawer
//   opens at its normal size. Not shown on screens the drawer already fills.
// * Close: the Close button (after Save) or Esc, back to the page behind (or the DocType's list when
//   the form was opened directly). The closed form does not stay in the browser history. A click on the dimmed area does not close it (half-filled forms
//   were lost by a stray click).
(() => {
	const OPEN = "alt-drawer-open";
	const FULL = "alt-drawer-full"; // expanded to the whole screen
	let base = null; // last page that was not a drawer
	let behind = null; // page shown behind the open drawer
	let overlay = null;
	let watcher = null; // keeps Bulk Actions and Close in the drawer's toolbar
	let actions = null; // the Bulk Actions dropdown (frappe.ui.Dropdown)

	const drawer = () => (document.body.classList.contains(OPEN) ? document.querySelector(".page-container.alt-drawer") : null);

	const is_new_form = () => {
		const [view, doctype, name] = frappe.get_route() || [];
		if (view !== "Form" || !doctype || !name) return false;
		const doc = locals[doctype]?.[name];
		return doc ? !!doc.__islocal : String(name).startsWith("new-");
	};

	// ---- Browser history ----
	// Each entry remembers the page it was opened from (alt_from) and its place in this tab's desk history
	// (alt_idx, 0 = the page the tab was opened with), so Close and the back arrow know what is before it.
	const push = history.pushState;
	const replace = history.replaceState;
	let at = history.state?.alt_idx || 0;
	history.pushState = function (state, ...rest) {
		at += 1;
		return push.call(this, { ...state, alt_from: frappe.container?.page?._route || "", alt_idx: at }, ...rest);
	};
	history.replaceState = function (state, ...rest) {
		const { alt_from, alt_idx } = history.state || {};
		const kept = alt_idx === undefined ? {} : { alt_from, alt_idx };
		return replace.call(this, state || alt_idx !== undefined ? { ...kept, ...state } : state, ...rest);
	};
	// for the back arrow of alantech_branding (PageActions.vue): is there a desk page before this one?
	window.alt_can_go_back = () => at > 0;

	// Back never opens an empty new form again: one that was closed, or left (sidebar, a link) without
	// typing anything. It goes on to the page before it. A form with something typed is kept.
	const touched = new Set();
	const closed = new Set();
	const new_name = () => {
		const name = decodeURIComponent(location.pathname.split("/").pop() || "");
		return /^new-.+-[a-z]{10}$/.test(name) ? name : null;
	};
	const touch = (e) => {
		const panel = drawer();
		const name = panel && new_name();
		if (!name || !(e.target instanceof Element)) return;
		if (e.type !== "click" ? panel.contains(e.target) : e.isTrusted && e.target.closest(PICKS)) touched.add(name);
	};
	// values given with a click: list options (their list can be outside the form), checks, stars, rows
	const PICKS = ".awesomplete li, [role=option], input[type=checkbox], .rating, .grid-add-row, .ql-editor";
	["input", "change", "click"].forEach((type) => document.addEventListener(type, touch, true));

	const to_list = () => {
		const [view, doctype] = frappe.get_route() || [];
		if (view === "Form" && !frappe.get_meta(doctype)?.issingle) frappe.set_route("List", doctype);
		else frappe.set_route("");
	};
	let skipping = null; // the page on screen while Back passes over a new form
	// true: this step of the browser's back / forward is handled here, Frappe does not open the page
	const pass_over = () => {
		const was = at;
		const now = history.state?.alt_idx || 0;
		if (now === was) {
			skipping = null; // opened with set_route, or only a tab of the form changed
			return false;
		}
		at = now;
		const router = frappe.router;
		const name = new_name();
		const kept = touched.has(name) && !closed.has(name);
		if (name && !kept && frappe.re_route[router.get_sub_path()] === undefined) {
			skipping = now < was ? router.current_sub_path : null;
			if (now === 0) to_list(); // the tab was opened with this form
			else history.back();
			return true;
		}
		// Back came to the page already on screen (it was opened before and after the new form): one more
		// (compared without the module in front: /desk/sales-and-crm/lead/... -> lead/...)
		if (skipping !== null && router.get_sub_path(router.path_on_screen()) === skipping) {
			if (now > 0) history.back();
			else {
				skipping = null;
				to_list();
			}
			return true;
		}
		skipping = null;
		return false;
	};
	// Frappe's own popstate handler calls route(), before any listener added here
	const route = frappe.router.route;
	frappe.router.route = async function (...args) {
		if (frappe.app && pass_over()) return;
		return route.apply(this, args);
	};

	// After a refresh the browser loads the earlier entries as new pages: a new form is gone by then, and
	// Frappe would open an empty one in its place
	if (performance.getEntriesByType("navigation")[0]?.type === "back_forward" && new_name()) {
		if (at > 0) history.back();
		else location.replace(location.pathname.replace(/\/[^/]*$/, ""));
	}

	// Close steps back in the browser history. Going to the page with set_route added it once more after
	// the new form, so the back arrow on it opened the closed form again.
	const close = () => {
		if (!drawer()) return;
		const name = new_name();
		if (name) closed.add(name);
		const from = history.state?.alt_from;
		const from_new = /(^|\/)new-[^/]*$/.test(from || ""); // another unsaved form: not a page to go back to
		if (from && !from_new && (!behind || behind._route === from)) return history.back();
		// opened directly, or by back / forward: the page takes the closed form's place in the history
		frappe.route_flags.replace_route = true;
		if (behind?._route) frappe.set_route(behind._route);
		else frappe.set_route("List", frappe.get_route()[1]);
	};

	const teardown = () => {
		document.body.classList.remove(OPEN, FULL);
		document.querySelectorAll(".alt-drawer").forEach((p) => p.classList.remove("alt-drawer"));
		// After Save the same form page stays as the full page: without Bulk Actions its own buttons
		// show again (alantech_desk.css), and Close would do nothing there.
		actions?.destroy();
		actions = null;
		document.querySelectorAll(".alt-drawer-actions, .alt-drawer-expand, .alt-drawer-close").forEach((el) => el.remove());
		if (behind) {
			behind.classList.remove("alt-drawer-behind");
			behind.style.removeProperty("top");
			behind.style.removeProperty("left");
			behind.querySelectorAll("[data-at-ghost]").forEach((el) => el.remove());
			if (behind !== frappe.container?.page) $(behind).hide();
			behind = null;
		}
		overlay?.remove();
		overlay = null;
		watcher?.disconnect();
		watcher = null;
	};

	// ---- Bulk Actions ----
	const LABEL = __("Bulk Actions");
	const GROUP_ICONS = { [__("Get Items From")]: "import", [__("Tools")]: "wrench" };

	// switched off by Frappe or a form script; the responsive classes (hidden-xs...) do not count
	const is_off = (el) => el.classList.contains("hide") || el.hidden || el.style.display === "none";

	const button_label = ($btn) =>
		($btn.find(".es-button__label").first().text() || $btn.text()).trim() ||
		$btn.attr("aria-label") ||
		$btn.attr("data-original-title") ||
		$btn.attr("title") ||
		"";

	// the menu closes (and takes the focus back) right after a row's click: act once that is done, so
	// a dialog or the first missing field keeps the focus
	const after_menu = (fn) => () => setTimeout(fn);

	const button_row = (el) => {
		const $btn = $(el);
		if (!el || is_off(el) || !button_label($btn)) return [];
		return [
			{
				label: button_label($btn),
				icon: ($btn.find("svg use").attr("href") || "").split("#icon-")[1],
				disabled: el.disabled || $btn.attr("aria-busy") === "true",
				onclick: after_menu(() => $btn.trigger("click")),
			},
		];
	};

	// a button with its own dropdown: a submenu with the same rows
	const group_row = (label, dropdown) => {
		if (!dropdown) return [];
		const rows = typeof dropdown.options === "function" ? dropdown.options() : dropdown.options;
		if (Array.isArray(rows) && !rows.length) return [];
		if (label === LABEL && Array.isArray(rows)) return rows; // a form's own Bulk Actions (employee.js)
		return [{ label, icon: GROUP_ICONS[label] || "list", submenu: Array.isArray(rows) ? rows : () => rows }];
	};

	const toolbar_rows = ($container) =>
		$container
			.filter((_, el) => !is_off(el))
			.children()
			.get()
			.filter((el) => !is_off(el))
			.flatMap((el) => {
				if (el.matches("button, a")) return button_row(el);
				return group_row(button_label($(el).children("button")), $(el).data("es_dropdown"));
			});

	const action_rows = (page) => [
		...toolbar_rows(page.custom_actions),
		...toolbar_rows(page.custom_mobile_actions),
		...toolbar_rows(page.icon_group),
		...button_row(page.btn_secondary[0]),
		...(is_off(page.actions_btn_group[0]) ? [] : group_row(__("Actions"), page.actions_dropdown)),
	];

	// ---- Expand / Restore ----
	const EXPAND_ICON = "M15 3h6v6M21 3l-7 7M9 21H3v-6M3 21l7-7";
	const RESTORE_ICON = "M20 10h-6V4M14 10l7-7M4 14h6v6M10 14l-7 7";

	const label_expand = (btn) => {
		const full = document.body.classList.contains(FULL);
		btn.querySelector("path").setAttribute("d", full ? RESTORE_ICON : EXPAND_ICON);
		btn.title = full ? __("Restore") : __("Expand");
		btn.setAttribute("aria-label", btn.title);
	};

	const make_expand = () => {
		const btn = $(`<button type="button" class="btn alt-drawer-expand">
			<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
				stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path/></svg></button>`)[0];
		btn.addEventListener("click", () => {
			document.body.classList.toggle(FULL);
			label_expand(btn);
		});
		label_expand(btn);
		return btn;
	};

	// Bulk Actions and Close go in Frappe's .page-actions, which alantech_branding's toolbar takes over as a whole, so
	// they move along with it: Bulk Actions first, Close right after Save in .standard-actions. Only
	// changed when needed, so the observer that calls this settles at once.
	const add_controls = () => {
		const panel = drawer();
		const page = panel?.page;
		const host = page?.page_actions?.[0];
		const standard = page?.standard_actions?.[0];
		if (!host || !standard) return;

		if (!actions) {
			actions = new frappe.ui.Dropdown({
				button: { label: LABEL, icon_right: "chevrons-up-down" },
				align: "end",
				options: () => action_rows(page),
			});
			$('<div class="alt-drawer-actions"></div>').append(actions.$trigger);
			// buttons shown or hidden later
			watcher?.observe(host, { subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden"] });
		}
		const wrap = actions.trigger_el.parentNode;
		if (host.firstElementChild !== wrap) host.prepend(wrap);
		const empty = !action_rows(page).length;
		if (wrap.classList.contains("hide") !== empty) wrap.classList.toggle("hide", empty);

		let btn = panel.querySelector(".alt-drawer-close");
		if (!btn) {
			btn = $(`<button type="button" class="btn alt-drawer-close" title="${__("Close")} (Esc)">
				<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
					stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>
				<span>${__("Close")}</span></button>`).on("click", close)[0];
		}
		if (btn.parentNode !== standard || btn.nextElementSibling) standard.appendChild(btn);

		// Expand goes before the title, in the toolbar of alantech_branding (PageActions.vue), once mounted
		const lead = panel.querySelector(".at-pa__lead");
		if (lead && !lead.querySelector(".alt-drawer-expand")) lead.prepend(make_expand());
	};

	let pending = 0;
	const watch = (panel) => {
		watcher = new MutationObserver(() => {
			if (pending) return;
			pending = requestAnimationFrame(() => {
				pending = 0;
				add_controls();
			});
		});
		watcher.observe(panel, { childList: true, subtree: true });
		add_controls();
	};

	$(document).on("page-change", () => {
		const page = frappe.container?.page;
		const scroller = document.querySelector(".main-section");
		const scroll = scroller ? scroller.scrollTop : 0; // still the previous page's scroll
		teardown();
		if (!page) return;
		if (!is_new_form()) {
			base = page;
			return;
		}
		document.body.classList.add(OPEN);
		page.classList.add("alt-drawer");
		page.scrollTop = 0;
		if (base && base !== page && document.body.contains(base)) {
			behind = base;
			const rect = document.getElementById("body")?.getBoundingClientRect();
			const top = rect ? rect.top : 0; // the page's top on screen, scrolled
			const view_top = scroller ? scroller.getBoundingClientRect().top : top; // the scroll area's top
			const above = top + scroll - view_top; // the page's offset inside the scroll area
			behind.style.top = `${Math.max(view_top, top)}px`;
			behind.style.left = `${rect ? rect.left : 0}px`;
			behind.classList.add("alt-drawer-behind");
			$(behind).show();
			behind.scrollTop = Math.max(0, scroll - above);
		}
		// dims the page behind; a click on it does nothing (Close button or Esc)
		overlay = $('<div class="alt-drawer-overlay"></div>').appendTo(document.body);
		watch(page);
	});

	$(document).on("keydown", (e) => {
		if (e.key !== "Escape" || !drawer()) return;
		if ($(".modal:visible").length || $(".awesomplete > ul:not([hidden])").length) return;
		if (actions?.is_open) return actions.close("escape"); // the menu first, then the drawer
		close();
	});

	// scroll inside the drawer
	const scroll_to = frappe.utils.scroll_to;
	frappe.utils.scroll_to = function (element, animate, additional_offset, element_to_be_scrolled, ...rest) {
		const panel = drawer();
		if (panel && !element_to_be_scrolled) {
			const el = element instanceof HTMLElement ? element : element?.[0];
			if (typeof element === "number" || (el && panel.contains(el))) element_to_be_scrolled = $(panel);
		}
		return scroll_to.call(this, element, animate, additional_offset, element_to_be_scrolled, ...rest);
	};

	// "Add <DocType>" from a list: drawer instead of the generic quick entry dialog
	const QuickEntry = frappe.ui.form?.QuickEntryForm;
	if (!QuickEntry) return;
	const DRAWER_FIRST = ["Customer"];
	const is_quick_entry = QuickEntry.prototype.is_quick_entry;
	QuickEntry.prototype.is_quick_entry = function () {
		const custom =
			!DRAWER_FIRST.includes(this.doctype) && frappe.ui.form[`${this.doctype.replace(/ /g, "")}QuickEntryForm`];
		if (!this.force && !custom && (frappe.get_route() || [])[0] !== "Form") return false;
		return is_quick_entry.call(this);
	};
})();
