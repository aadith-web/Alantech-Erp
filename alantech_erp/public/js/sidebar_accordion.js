// Sidebar navigation, every module (Frappe's workspace sidebar, frappe/ui/sidebar):
// 0. Every group starts closed when the sidebar is drawn (reload, change of module), whatever was
//    open before; only the group holding the active row is opened (see 2).
// 1. Accordion: opening a menu group (Employee, Attendance, ...) closes the other open groups at
//    the same level. Only real clicks on a group heading do this; groups nested inside the opened
//    one keep their own state.
// 2. On every page change the sidebar shows the active row: its group (and any parent group) is
//    opened, the other groups at those levels are closed, and the sidebar scrolls smoothly so the
//    highlighted row is in view (only when it is not already fully visible). Moving to a row
//    outside every group (Home) closes them all.
// Frappe still builds every row, link and permission check, and still lights the active row
// (find_active_item / .active-sidebar); this only opens / closes groups and scrolls. In the
// collapsed icon rail Frappe shows every group open on purpose, so no group is closed there.
// Frappe saves each click in localStorage ("section-breaks-state"); that is not used here, since
// groups always start closed.
(function () {
	const sidebar = () => frappe.app && frappe.app.sidebar;
	const el_of = (item) => item && item.wrapper && item.wrapper[0];

	// a group the user can open and close (Frappe gives it a drop icon)
	const is_group = (item) =>
		item &&
		frappe.ui.sidebar_item &&
		item instanceof frappe.ui.sidebar_item.TypeSectionBreak &&
		item.$drop_icon &&
		item.$nested_items &&
		el_of(item);

	// every group in the sidebar on screen, nested ones included
	function groups(s = sidebar()) {
		const out = [];
		const walk = (items) =>
			(items || []).forEach((item) => {
				if (is_group(item)) out.push(item);
				if (item && item.items && item.items.length) walk(item.items);
			});
		walk(s && s.items);
		return out;
	}

	// the icon rail: Frappe opens every group while it is collapsed (sidebar-expand)
	const in_rail = (s) => !s.sidebar_expanded && !(s.panel_can_close && s.panel_can_close());

	// close the open groups beside `keep` (same parent), returns how many it closed
	function close_siblings(keep, all) {
		const parent = el_of(keep).parentElement;
		let closed = 0;
		all.forEach((g) => {
			if (g === keep || g.collapsed || el_of(g).parentElement !== parent) return;
			g.close();
			closed++;
		});
		return closed;
	}

	// ---- scrolling ----------------------------------------------------------------------------
	function scroller_of(node) {
		for (let el = node && node.parentElement; el && el !== document.body; el = el.parentElement) {
			const oy = getComputedStyle(el).overflowY;
			if ((oy === "auto" || oy === "scroll") && el.scrollHeight > el.clientHeight) return el;
		}
		return null;
	}

	const reduced_motion = () =>
		window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

	// Bring `row` into view, centred, if any part of it is hidden. The group heading above it
	// comes along when there is room.
	function reveal(row, heading) {
		const box = scroller_of(row);
		if (!box || !box.clientHeight || !row.offsetParent) return;
		const view = box.getBoundingClientRect();
		const r = row.getBoundingClientRect();
		const pad = 8;
		if (r.top >= view.top + pad && r.bottom <= view.bottom - pad) return;

		let top = box.scrollTop + (r.top - view.top) - (box.clientHeight - r.height) / 2;
		if (heading) {
			// keep the heading on screen too when the row still fits below it
			const h = heading.getBoundingClientRect();
			const heading_top = box.scrollTop + (h.top - view.top) - pad;
			const row_bottom = box.scrollTop + (r.bottom - view.top) + pad;
			if (row_bottom - heading_top <= box.clientHeight) top = Math.min(top, heading_top);
		}
		top = Math.max(0, Math.min(top, box.scrollHeight - box.clientHeight));
		box.scrollTo({ top, behavior: reduced_motion() ? "auto" : "smooth" });
	}

	// ---- 1. accordion on click ------------------------------------------------------------------
	// Frappe's handler sits on the heading itself and runs first; this one, on the document, sees
	// the result. Only clicks made by the user (not Frappe's own .click() calls).
	document.addEventListener("click", (e) => {
		if (!e.isTrusted) return;
		const heading =
			e.target instanceof Element &&
			e.target.closest(".body-sidebar .section-item > .standard-sidebar-item");
		const s = sidebar();
		if (!heading || !s || in_rail(s)) return;
		const all = groups(s);
		const opened = all.find((g) => g.wrapper.find(".standard-sidebar-item")[0] === heading);
		if (!opened || opened.collapsed) return;
		if (close_siblings(opened, all)) {
			// the groups above may have shrunk: keep the opened group where the user can see it
			requestAnimationFrame(() => reveal(heading, null));
		}
	});

	// ---- 2. active row on every page change -----------------------------------------------------
	let pending = 0;
	let last_row = null; // the active row last time, to tell a page change from a mere refresh
	function show_active() {
		const s = sidebar();
		const row = s && s.active_item && s.active_item[0];
		if (!row || !row.isConnected) return;
		const all = groups(s);
		// the groups holding the row, outermost first
		const chain = all.filter((g) => el_of(g).contains(row));
		const moved = row !== last_row;
		last_row = row;
		if (!in_rail(s)) {
			chain.forEach((g) => {
				if (g.collapsed) g.open();
				close_siblings(g, all);
			});
			// a row outside every group (Home): only on arrival, so a group opened by hand while
			// staying on the page is left alone
			if (!chain.length && moved) all.forEach((g) => !g.collapsed && g.close());
		}
		const inner = chain[chain.length - 1];
		reveal(row, inner ? inner.wrapper.find(".standard-sidebar-item")[0] : null);
	}

	// after Frappe has drawn and lit the row (two frames: groups open / close first)
	function schedule() {
		if (pending) cancelAnimationFrame(pending);
		pending = requestAnimationFrame(() => {
			pending = requestAnimationFrame(() => {
				pending = 0;
				try {
					show_active();
				} catch (err) {
					console.error("Sidebar accordion", err);
				}
			});
		});
	}

	function patch() {
		const Sidebar = frappe.ui && frappe.ui.Sidebar;
		if (!Sidebar || !frappe.ui.sidebar_item || !frappe.ui.sidebar_item.TypeSectionBreak) {
			return setTimeout(patch, 50);
		}
		// every group is drawn closed, after Frappe has applied the saved state
		const section = frappe.ui.sidebar_item.TypeSectionBreak.prototype;
		if (!section.__altStartClosed) {
			section.__altStartClosed = true;
			const enable_collapsible = section.enable_collapsible;
			section.enable_collapsible = function (...args) {
				const out = enable_collapsible.apply(this, args);
				if (this.$drop_icon) this.close();
				return out;
			};
		}

		const proto = Sidebar.prototype;
		if (proto.__altAccordion) return;
		proto.__altAccordion = true;
		const highlight = proto.highlight_active_item;
		proto.highlight_active_item = function (...args) {
			const out = highlight.apply(this, args);
			schedule();
			return out;
		};
		// a sidebar drawn before this ran
		if (sidebar()) schedule();

		// the panel opened (rail expanded, phone drawer opened): the row may only now be visible
		$(document).on("sidebar-expand", schedule);
		const watch = () => {
			const container = document.querySelector(".body-sidebar-container");
			if (!container) return setTimeout(watch, 200);
			let was = container.classList.contains("expanded");
			new MutationObserver(() => {
				const now = container.classList.contains("expanded");
				if (now && !was) setTimeout(schedule, 320); // after the open transition
				was = now;
			}).observe(container, { attributes: true, attributeFilter: ["class"] });
		};
		watch();
	}
	patch();
})();
