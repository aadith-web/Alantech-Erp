// Forms without a Connections tab: the linked-document cards (Frappe's Connections block: links,
// counts, open badges, "+" buttons, reports) at the bottom of the right side panel, instead of above
// the fields. A form that has a Connections tab keeps them there, and so keeps the tab
// (alantech_branding's globalTabDesign.js draws it as the Employee form's).
// Look: Employee Grade's Linked HR Workflows (employee_grade.js); styles: alantech_desk.css
// (.at-side-conn), on top of alantech_branding's side panel design (.at-gtd).
//
// Frappe still builds the block and owns its clicks, permissions and counts
// (frappe/form/dashboard.js). Its one element is moved, never copied, so nothing is rewired: this
// adds only the card's icon, its "n records" line and a click on the whole card.
//
// It stays in the form, where Frappe puts it, when there is no side panel to hold it: below 993px
// (the panel is off screen there), or with the Form Sidebar setting off.
(() => {
	// Employee: its Connections tab is a hub of its own (search, category chips, the Overview's
	// "Open Hub" card). Employee Grade: draws the same three links in the panel itself.
	// The rest are builders with their own page (globalTabDesign.js SKIP_DOCTYPES): no side panel design.
	const KEEP_IN_FORM = ["Employee", "Employee Grade", "DocType", "Customize Form", "Workspace", "Print Format"];

	const HR_MODULES = ["HR", "Payroll"];

	// HR doctypes: their connection cards are hidden unless the user has an HR or Employee role.
	// The server sends the list (setup/hr_access.py); it is empty for HR users.
	const HR_DOCTYPES = new Set((frappe.boot && frappe.boot.alantech_hr_doctypes) || []);
	function hide_hr_cards(frm) {
		if (!HR_DOCTYPES.size) return;
		const area = frm.dashboard && frm.dashboard.links_area;
		if (!area || !area.wrapper) return;
		area.wrapper[0].querySelectorAll(".document-link[data-doctype]").forEach((card) => {
			card.style.display = HR_DOCTYPES.has(card.dataset.doctype) ? "none" : "";
		});
	}

	// Frappe's side panel is a fixed, closed overlay up to 992px
	const WIDE = window.matchMedia("(min-width: 993px)");

	const ICONS = {
		link: '<path d="M9 17H7A5 5 0 0 1 7 7h2M15 7h2a5 5 0 1 1 0 10h-2M8 12h8"/>',
		fingerprint: '<path d="M12 10a2 2 0 0 0-2 2c0 1 0 3-1 5M14 13.1c0 2.4-.4 4.6-1.2 6.4M17.3 20c.3-1.4.7-3.6.7-7a6 6 0 0 0-9-5.2M6 10.5c-.4 1-.6 2-.5 3.5 0 1.5-.3 3-1 4M21 12a9 9 0 0 0-14.3-7.3"/>',
		exit: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
		clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
		calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/>',
		wallet: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M16 12h2M3 10h18"/>',
		receipt: '<path d="M5 3v18l2-1 2 1 2-1 2 1 2-1 2 1 2-1V3l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M9 8h6M9 12h6M9 16h4"/>',
		cap: '<path d="M22 10 12 5 2 10l10 5 10-5Z"/><path d="M6 12v5c3 2 9 2 12 0v-5"/>',
		users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
		file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>',
		chart: '<path d="M3 3v18h18"/><path d="M8 17v-5M13 17V8M18 17v-8"/>',
	};
	const icon = (name, size) =>
		`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;

	// card icon by doctype name, first match wins
	const CARD_ICONS = [
		[/attendance|checkin/i, "fingerprint"],
		[/separation|exit|full and final/i, "exit"],
		[/shift|timesheet|schedule/i, "clock"],
		[/leave|holiday|appointment|event/i, "calendar"],
		[/salary|payroll|payment|bank|loan|journal|ledger|advance/i, "wallet"],
		[/invoice|expense|claim|receipt|order|quotation/i, "receipt"],
		[/training|appraisal|goal|skill/i, "cap"],
		[/employee|user|customer|supplier|contact|lead|applicant/i, "users"],
	];
	const TONES = ["blue", "green", "amber"];

	const esc = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
	const block = (frm) => frm.dashboard.links_area.wrapper[0];
	// The tab the doctype gives to the block (Tab Break's Show Dashboard: Connections on most forms,
	// Dashboard on Company and Expense Claim). Without one Frappe puts the block above the fields.
	const hasOwnTab = (frm) =>
		(frm.layout.tabs || []).some((tab) => tab.df.show_dashboard && tab.wrapper[0].contains(block(frm)));
	const inPanel = (frm) => !!block(frm).closest(".at-side-conn");

	// back to its place in the form (marked by an empty comment node)
	function restore(frm) {
		const home = frm.dashboard.__atConnHome;
		if (home && inPanel(frm)) home.before(block(frm));
	}

	function panelOf(frm) {
		const column = frm.page.sidebar && frm.page.sidebar[0];
		if (!WIDE.matches || !frm.sidebar || !column || getComputedStyle(column).display === "none") return null;
		return column.querySelector(".form-sidebar");
	}

	function place(frm) {
		const panel = panelOf(frm);
		if (!panel) return restore(frm);

		let box = panel.querySelector(":scope > .at-side-conn");
		if (!box) {
			const title = HR_MODULES.includes(frm.meta.module) ? __("Linked HR Workflows") : __("Linked Documents");
			box = document.createElement("div");
			box.className = "sidebar-section at-side-conn";
			box.innerHTML = `<div class="at-side-conn__title">${icon("link", 14)} ${esc(title)}</div>`;
		}
		const links = block(frm);
		if (!frm.dashboard.__atConnHome) {
			frm.dashboard.__atConnHome = document.createComment("connections");
			links.after(frm.dashboard.__atConnHome);
		}
		if (links.parentNode !== box) box.append(links);
		panel.append(box); // last in the panel
		decorate(frm);
	}

	/* icon, "n records" line and whole-card click, once per card */
	function decorate(frm) {
		block(frm)
			.querySelectorAll(".document-link")
			.forEach((card, i) => {
				if (card.querySelector(":scope > .at-side-conn__icon")) return;
				const { doctype, report } = card.dataset;
				const name = report ? "chart" : (CARD_ICONS.find(([match]) => match.test(doctype)) || [null, "file"])[1];
				card.insertAdjacentHTML(
					"afterbegin",
					`<span class="at-side-conn__icon" data-tone="${TONES[i % TONES.length]}">${icon(name, 16)}</span>`
				);
				card.querySelector(".document-link-badge, .report-link-badge").insertAdjacentHTML(
					"beforeend",
					`<span class="at-side-conn__sub">${report ? esc(__("Report")) : ""}</span>`
				);
				card.querySelector(".btn-new")?.setAttribute("title", __("New {0}", [__(doctype)]));

				// Frappe's own link opens the list / report; the rest of the card passes its click on
				const link = card.querySelector(".badge-link, .report-link");
				link.setAttribute("role", "link");
				link.setAttribute("tabindex", "0");
				link.addEventListener("keydown", (e) => e.key === "Enter" && link.click());
				card.addEventListener("click", (e) => {
					if (inPanel(frm) && !e.target.closest("a, button, .open-notification")) link.click();
				});
			});
		paintCounts(frm);
	}

	// "3 records" from Frappe's own count badge, which it hides when there are none
	function paintCounts(frm) {
		const dash = frm.dashboard;
		const counted = dash.__atConnCounted === frm.docname;
		block(frm)
			.querySelectorAll(".document-link[data-doctype]")
			.forEach((card) => {
				const sub = card.querySelector(".at-side-conn__sub");
				if (!sub) return;
				const badge = card.querySelector(".count");
				const count = badge && !badge.classList.contains("hidden") ? badge.textContent.trim() : "";
				if (!dash.data?.fieldname) sub.textContent = ""; // Frappe counts nothing on these
				else if (!counted) sub.textContent = "…";
				else if (count === "?") sub.textContent = __("View records");
				else sub.textContent = count === "1" ? __("1 record") : __("{0} records", [count || 0]);
			});
	}

	function patch(frm) {
		const dash = frm.dashboard;
		if (!dash?.links_area || dash.__atConn || hasOwnTab(frm)) return;
		dash.__atConn = true;

		// Frappe empties the side panel and builds it again on every render (each save, each
		// document): jQuery would drop the cards' click handlers with it, so they leave it first
		const render = frm.render_form;
		frm.render_form = function () {
			restore(frm);
			return render.apply(this, arguments);
		};

		// the panel is ready by now, and the tabs are refreshed after this: a Connections tab with
		// nothing else in it hides itself (Frappe's Tab.refresh)
		const refresh = dash.refresh;
		dash.refresh = function () {
			dash.__atConnCounted = null;
			const out = refresh.apply(this, arguments);
			place(frm);
			hide_hr_cards(frm);
			return out;
		};

		// Frappe counts once the block is seen; in the panel it can start below the fold, and the
		// same call fills the activity heatmap at the top of the form
		const observe = dash.observe_link_render;
		dash.observe_link_render = function () {
			if (!inPanel(frm)) return observe.apply(this, arguments);
			if (!block(frm).classList.contains("hide-control")) this.set_open_count();
		};

		const badges = dash.update_badges;
		dash.update_badges = function () {
			const out = badges.apply(this, arguments);
			dash.__atConnCounted = frm.docname;
			paintCounts(frm);
			return out;
		};

		// frm.dashboard.hide() / show() cover the links too, wherever they sit
		const toggle = dash.toggle_visibility;
		dash.toggle_visibility = function (show) {
			block(frm).classList.toggle("at-side-conn-off", !show);
			return toggle.apply(this, arguments);
		};
	}

	frappe.ui.form.on("*", {
		setup(frm) {
			// connections_button.js: these show the links as a header Connections button
			const asButton = frappe.ui.form.at_connections_button;
			if (asButton && asButton.has(frm.doctype)) return;
			if (!frm.meta.istable && !KEEP_IN_FORM.includes(frm.doctype)) patch(frm);
		},
		refresh(frm) {
			hide_hr_cards(frm);
		},
	});

	// window resized across the breakpoint: other forms follow on their next refresh
	WIDE.addEventListener("change", () => {
		const frm = window.cur_frm;
		if (!frm?.dashboard?.__atConn) return;
		place(frm);
		if (frm.layout.is_tabbed_layout()) frm.layout.refresh_tabs();
	});
})();
