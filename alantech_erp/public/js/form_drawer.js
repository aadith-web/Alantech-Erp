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
// * Close: the Close button in the drawer's toolbar (after Save) or Esc, back to the page behind (or
//   the DocType's list when the form was opened directly). A click on the dimmed area does not close
//   it (half-filled forms were lost by a stray click). The button is added to alantech_branding's
//   toolbar (or Frappe's page head without it) and put back when the toolbar is redrawn. After Save
//   the record is no longer new: it shows as the full page.
(() => {
	const OPEN = "alt-drawer-open";
	let base = null; // last page that was not a drawer
	let behind = null; // page shown behind the open drawer
	let overlay = null;
	let watcher = null; // keeps the Close button in the drawer's toolbar

	const drawer = () => (document.body.classList.contains(OPEN) ? document.querySelector(".page-container.alt-drawer") : null);

	const is_new_form = () => {
		const [view, doctype, name] = frappe.get_route() || [];
		if (view !== "Form" || !doctype || !name) return false;
		const doc = locals[doctype]?.[name];
		return doc ? !!doc.__islocal : String(name).startsWith("new-");
	};

	const close = () => {
		if (!drawer()) return;
		if (behind?._route) frappe.set_route(behind._route);
		else frappe.set_route("List", frappe.get_route()[1]);
	};

	const teardown = () => {
		document.body.classList.remove(OPEN);
		document.querySelectorAll(".alt-drawer").forEach((p) => p.classList.remove("alt-drawer"));
		// After Save the same form page stays as the full page: drop the drawer's Close button, which
		// would otherwise stay in its toolbar and do nothing (close() only acts on an open drawer).
		document.querySelectorAll(".alt-drawer-close").forEach((b) => b.remove());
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

	// Close button right after Save / Add. It goes into the same wrapper as the primary button
	// (alantech_branding's toolbar moves Frappe's primary button into .at-pa-extra--primary), so the
	// two are one unit that never wraps apart (alantech_desk.css). The toolbar can mount after the
	// drawer opens: a Close added earlier is moved there once the wrapper exists. Only added or
	// moved when needed, so the observer that calls this settles at once.
	const add_controls = () => {
		const panel = drawer();
		if (!panel) return;
		// forms: the toolbar adopts Frappe's whole .page-actions, Save is in its .standard-actions;
		// list-style pages: Save is in .at-pa-extra--primary
		const target =
			panel.querySelector(".at-pa .at-pa__native .standard-actions") ||
			panel.querySelector(".at-pa .at-pa-extra--primary") ||
			panel.querySelector(".at-pa") ||
			panel.querySelector(".page-head .standard-actions") ||
			panel.querySelector(".page-head .page-actions");
		if (!target) return;
		let btn = panel.querySelector(".alt-drawer-close");
		if (!btn) {
			btn = $(`<button type="button" class="btn alt-drawer-close" title="${__("Close")} (Esc)">
				<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
					stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>
				<span>${__("Close")}</span></button>`).on("click", close)[0];
		}
		if (btn.parentNode !== target || btn.nextElementSibling) target.appendChild(btn);
	};

	let pending = 0;
	const watch = (panel) => {
		add_controls();
		watcher = new MutationObserver(() => {
			if (pending) return;
			pending = requestAnimationFrame(() => {
				pending = 0;
				add_controls();
			});
		});
		watcher.observe(panel, { childList: true, subtree: true });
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
