// Employee profile (HRMS employee_profile.vue, an island with an open shadow root): a "Uniform"
// item after "Assets" in the sidebar. Its panel lists the submitted uniform issues of the employee
// shown (date, source, pieces and items); a click opens the Employee Uniform Issue. HRMS is not
// changed: the item is added to the rendered sidebar, and the panel is shown in the content column
// in place of the section Vue renders. Server: employee_uniform_issue.get_employee_uniforms.
// Same approach as employee_company_policy_list.js, with its own class names.
// Header button: HR gets "Issue Uniform"; an employee on their own profile gets "Request Uniform", which
// sends a Uniform Reissue Request to HR (uniform_reissue_request.request_uniform). The button is only the
// way in: the server checks every permission again.
(() => {
	if (window.__alt_uniform_profile) return;
	window.__alt_uniform_profile = true;

	const METHOD = "alantech_erp.alantech.doctype.employee_uniform_issue.employee_uniform_issue.get_employee_uniforms";
	const REQUEST_MODULE = "alantech_erp.alantech.doctype.uniform_reissue_request.uniform_reissue_request";
	const REQUEST_METHOD = `${REQUEST_MODULE}.get_employee_requests`;
	const HR_ROLES = ["HR User", "HR Manager", "System Manager"]; // HR_ROLES of uniform_reissue_request.py
	const ISSUE_DOCTYPE = "Employee Uniform Issue";
	const REQUEST_DOCTYPE = "Uniform Reissue Request";
	const LABEL = "Uniform";
	const ACTIVE = "bg-surface-gray-2";
	const IDLE = "bg-transparent";
	// .alt-uf-btn: the theme's secondary button (alantech_branding alantech_buttons.css). The theme's
	// .btn rules do not reach into the shadow root, but its --atb-* variables are inherited, so the
	// button reads them (fallbacks are the theme's values).
	const CSS = `.alt-uf-panel { display: none; } .alt-uf-on > .alt-uf-panel { display: block; } .alt-uf-on > :not(.alt-uf-panel) { display: none !important; }
.alt-uf-btn { appearance: none; display: inline-flex; align-items: center; justify-content: center; gap: var(--atb-gap, 8px); box-sizing: border-box; height: var(--atb-h-sm, 34px); padding: 0 var(--atb-px-sm, 12px); border: 1px solid var(--atb-sec-line, #d0d5dd); border-radius: var(--atb-radius-sm, 8px); background: var(--atb-sec-bg, #ffffff); color: var(--atb-sec-ink, #1a1a1a); font-family: var(--atb-font, inherit); font-size: var(--atb-fs-sm, 13px); font-weight: 500; line-height: 1; white-space: nowrap; cursor: pointer; transition: background-color .2s ease, border-color .2s ease, color .2s ease; }
.alt-uf-btn:hover { background: var(--atb-sec-bg-hover, #f2f4f7); border-color: var(--atb-sec-line-hover, #258db6); color: var(--atb-sec-ink-hover, #258db6); }
.alt-uf-btn:active { background: var(--atb-sec-bg-active, #e3e6ee); border-color: var(--atb-sec-line-hover, #258db6); }
.alt-uf-btn:focus-visible { outline: 2px solid var(--atb-focus, #258db6); outline-offset: 2px; }`;

	let panel_open = false;
	let open_column = null; // the content column the panel is in
	let open_previous = []; // the sidebar buttons that were active before the panel opened
	let cache = { employee: null, rows: null, requests: null }; // rows: issues, requests: reissue requests
	let loading = false;
	let loading_since = 0;

	// Lucide "shirt" drawn inline: the desk's icon CSS does not include it, so a lucide-* class shows nothing
	function shirt_icon() {
		const NS = "http://www.w3.org/2000/svg";
		const svg = document.createElementNS(NS, "svg");
		svg.setAttribute("viewBox", "0 0 24 24");
		svg.setAttribute("fill", "none");
		svg.setAttribute("stroke", "currentColor");
		svg.setAttribute("stroke-width", "2");
		svg.setAttribute("stroke-linecap", "round");
		svg.setAttribute("stroke-linejoin", "round");
		svg.setAttribute("width", "16");
		svg.setAttribute("height", "16");
		svg.style.flexShrink = "0";
		const path = document.createElementNS(NS, "path");
		path.setAttribute(
			"d",
			"M20.38 3.46 16 2a4 4 0 0 1-8 0L3.62 3.46a2 2 0 0 0-1.34 2.23l.58 3.57a1 1 0 0 0 .99.84H6v10c0 1.1.9 2 2 2h8a2 2 0 0 0 2-2V10h2.15a1 1 0 0 0 .99-.84l.58-3.57a2 2 0 0 0-1.34-2.23z",
		);
		svg.append(path);
		return svg;
	}

	function text(tag, cls, value) {
		const el = document.createElement(tag);
		if (cls) el.className = cls;
		el.textContent = value ?? "";
		return el;
	}

	// Count pill on the right edge, like the Documents and Assets counts
	function set_total(button, n) {
		const current = button.querySelector(":scope > [data-alt-uf-total]");
		if (!n) {
			current?.remove();
			return;
		}
		if (current && current.textContent === String(n)) return;
		current?.remove();
		const pill = text("span", "ml-auto shrink-0 text-ink-gray-6", String(n));
		pill.style.cssText =
			"font-size:11px;min-width:20px;height:20px;padding:0 6px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;background:var(--surface-gray-2,#edf0f5)";
		pill.setAttribute("data-alt-uf-total", "");
		pill.title = __("Uniform issues");
		button.append(pill);
	}

	function employee_from_route() {
		// The Employee form's route, wherever it is opened: HR Setup, HR & Payroll, or the Employee Self
		// Service portal (/desk/employee-self-service/...), where the signed-in user's own record opens.
		const route = frappe.get_route ? frappe.get_route() : [];
		if (route[0] === "Form" && route[1] === "Employee" && route[2]) return route[2];
		const path = window.location.pathname;
		if (!path.includes("/hr-setup/employee/")) return null;
		const name = path.split("/hr-setup/employee/")[1].split("/")[0];
		return name ? decodeURIComponent(name) : null;
	}

	// The profile renders inside the island's shadow root; find the one that has the sidebar's Assets item
	function find_profile_root() {
		for (const host of document.getElementsByClassName("frappe-island")) { // kept by the browser: no search twice a second
			const root = host.shadowRoot;
			if (root && desktop_nav(root)) return root;
		}
		return null;
	}

	function desktop_nav(root) {
		return [...root.querySelectorAll("aside div.hidden")].find((div) =>
			[...div.querySelectorAll(":scope > button")].some((b) => b.textContent.trim().startsWith("Assets")),
		);
	}

	function assets_button(nav) {
		return [...nav.querySelectorAll(":scope > button")].find((b) => b.textContent.trim().startsWith("Assets"));
	}

	function column_of(nav) {
		return assets_button(nav).closest("aside").nextElementSibling;
	}

	function add_style(root) {
		if (root.querySelector("style[data-alt-uf]")) return;
		const style = document.createElement("style");
		style.setAttribute("data-alt-uf", "");
		style.textContent = CSS;
		root.appendChild(style);
	}

	function set_button_state(button, active) {
		if (!button) return;
		button.classList.toggle(ACTIVE, active);
		button.classList.toggle(IDLE, !active);
	}

	function show_panel(nav, employee, scroll) {
		const column = column_of(nav);
		if (!column) return;
		let panel = column.querySelector(":scope > .alt-uf-panel");
		if (!panel) {
			panel = document.createElement("div");
			panel.className = "alt-uf-panel px-4 sm:px-0 space-y-3";
			panel.style.scrollMarginTop = "170px"; // keeps the heading below the sticky header and tabs
			column.prepend(panel);
		}
		if (!panel_open) {
			open_previous = [...nav.querySelectorAll(":scope > button")].filter((b) => b.classList.contains(ACTIVE));
		}
		open_column = column;
		column.classList.add("alt-uf-on");
		panel_open = true;
		[...nav.querySelectorAll(":scope > button")].forEach((b) => set_button_state(b, false));
		set_button_state(nav.querySelector(":scope > button[data-alt-uf]"), true);
		render(panel, employee);
		if (scroll) panel.scrollIntoView({ behavior: "smooth", block: "start" });
	}

	// Leave the panel and show Vue's content again. `restore` puts back the sidebar button that was
	// active before the panel opened (a click outside the sidebar, where Vue has not changed section).
	function hide_panel(restore) {
		if (!panel_open) return;
		panel_open = false;
		open_column?.classList.remove("alt-uf-on");
		const root = find_profile_root();
		const nav = root && desktop_nav(root);
		if (nav) {
			set_button_state(nav.querySelector(":scope > button[data-alt-uf]"), false);
			if (restore) {
				[...nav.querySelectorAll(":scope > button")].forEach((b) => set_button_state(b, false));
				open_previous.forEach((b) => b.isConnected && set_button_state(b, true));
			}
		}
		open_column = null;
	}

	function render(panel, employee) {
		panel.replaceChildren(text("p", "text-p-base text-ink-gray-5", __("Loading uniform issues…")));
		const cached = cache.employee === employee && cache.rows && cache.requests;
		const load = cached
			? Promise.resolve(cache)
			: Promise.all([frappe.xcall(METHOD, { employee }), frappe.xcall(REQUEST_METHOD, { employee })]).then(
				([rows, requests]) => {
					cache = { employee, rows, requests };
					return cache;
				});
		load.then(({ rows, requests }) => {
			if (!panel.isConnected || !panel.parentElement?.classList.contains("alt-uf-on")) return;
			const parts = [head_row(rows.length, employee)];

			parts.push(section(__("Issued"), rows.length
				? list_of(rows.map(issue_row))
				: text("p", "text-p-base text-ink-gray-5", __("No uniform has been issued to this employee."))));

			const own = is_own_view(employee);
			parts.push(section(`${own ? __("Uniform Requests") : __("Reissue Requests")} (${requests.length})`, requests.length
				? list_of(requests.map(request_row))
				: text("p", "text-p-base text-ink-gray-5", own ? __("No uniform request.") : __("No reissue request."))));

			panel.replaceChildren(...parts);
		}).catch(() => {
			panel.replaceChildren(text("p", "text-p-base text-ink-red-3", __("Could not load uniform issues.")));
		});
	}

	function section(title, body) {
		const wrap = text("div", "flex flex-col gap-2");
		wrap.append(text("div", "text-p-sm font-medium text-ink-gray-5 uppercase", title), body);
		return wrap;
	}

	function list_of(nodes) {
		const list = document.createElement("div");
		list.className = "flex flex-col gap-2";
		for (const node of nodes) list.appendChild(node);
		return list;
	}

	// The signed-in user, not HR, on their own profile: they request a uniform instead of issuing one.
	// Also for the store and other designations that may create an issue: not to themselves from here.
	function is_own_view(employee) {
		return !frappe.user.has_role(HR_ROLES) && !!employee && frappe.boot.alantech_employee === employee;
	}

	// "Request Uniform": the request is created for the signed-in employee and sent to HR in one step
	function ask_uniform(employee) {
		const dialog = new frappe.ui.Dialog({
			title: __("Request Uniform"),
			fields: [
				{
					fieldname: "uniform_item", fieldtype: "Link", options: "Item", label: __("Uniform Item"), reqd: 1,
					only_select: 1, get_query: () => ({ query: `${REQUEST_MODULE}.uniform_item_query` }),
				},
				{ fieldname: "size", fieldtype: "Data", label: __("Size") },
				{ fieldname: "qty", fieldtype: "Float", label: __("Qty"), default: 1, reqd: 1, non_negative: 1 },
				{
					fieldname: "reason", fieldtype: "Select", label: __("Reason"), reqd: 1,
					options: ["", "Damage", "Lost", "Size Issue", "Stain", "Torn", "Other"], // REASONS on the server
				},
				{ fieldname: "reason_detail", fieldtype: "Small Text", label: __("Reason in Detail"), reqd: 1 },
				{ fieldname: "photo", fieldtype: "Attach Image", label: __("Photo") },
			],
			primary_action_label: __("Submit Request"),
			primary_action(values) {
				dialog.disable_primary_action();
				frappe
					.xcall(`${REQUEST_MODULE}.request_uniform`, values)
					.then(() => {
						dialog.hide();
						frappe.show_alert({ message: __("Request sent to HR for approval."), indicator: "green" });
						reload(employee);
					})
					.catch(() => dialog.enable_primary_action());
			},
		});
		dialog.show();
	}

	// Read the lists again; the open panel is drawn again when it still shows this employee
	function reload(employee) {
		cache = { employee: null, rows: null, requests: null };
		const panel = panel_open && open_column?.querySelector(":scope > .alt-uf-panel");
		if (panel && employee_from_route() === employee) render(panel, employee);
	}

	// Heading with the count and one button: "Request Uniform" on the user's own profile, otherwise
	// "Issue Uniform" for users who may create an Employee Uniform Issue (opens a new record for this
	// employee; saving is checked by the server).
	function head_row(count, employee) {
		const row = text("div", "flex items-center justify-between gap-3 flex-wrap");
		row.append(text("div", "text-p-lg font-semibold text-ink-gray-8", `${LABEL} (${count})`));
		const actions = text("div", "flex items-center gap-2");
		const link = (label, onclick) => {
			// secondary button, styled by .alt-uf-btn in CSS above
			const button = text("button", "alt-uf-btn", `+ ${label}`);
			button.type = "button";
			button.addEventListener("click", onclick);
			return button;
		};
		if (is_own_view(employee)) {
			if (frappe.model.can_create(REQUEST_DOCTYPE)) {
				actions.append(link(__("Request Uniform"), () => ask_uniform(employee)));
			}
		} else if (frappe.model.can_create(ISSUE_DOCTYPE)) {
			actions.append(link(__("Issue Uniform"), () => frappe.new_doc(ISSUE_DOCTYPE, { employee })));
		}
		row.append(actions);
		return row;
	}

	function request_row(row) {
		const item = document.createElement("button");
		item.type = "button";
		item.className = "w-full text-left flex items-center justify-between gap-3 rounded-6 border px-4 py-3 bg-surface-white hover:bg-surface-gray-2";
		const info = document.createElement("div");
		info.className = "min-w-0";
		const name = [row.item_name || row.uniform_item, row.size].filter(Boolean).join(" ");
		info.append(
			text("div", "text-p-base font-medium text-ink-gray-8 truncate", `${name} × ${row.qty}`),
			text("div", "text-p-sm text-ink-gray-5 truncate", [
				frappe.datetime.str_to_user(row.request_date),
				row.reason ? __(row.reason) : null,
			].filter(Boolean).join(" · ")),
		);
		item.append(info, text("span", "text-p-sm text-ink-gray-5 shrink-0", __(row.status)));
		item.addEventListener("click", () => frappe.set_route("Form", REQUEST_DOCTYPE, row.name));
		return item;
	}

	function issue_row(row) {
		const item = document.createElement("button");
		item.type = "button";
		item.className = "w-full text-left flex items-center justify-between gap-3 rounded-6 border px-4 py-3 bg-surface-white hover:bg-surface-gray-2";
		const info = document.createElement("div");
		info.className = "min-w-0";
		const items = (row.items || [])
			.map((i) => `${i.item_name}${i.size ? ` (${i.size})` : ""} × ${i.qty}`)
			.join(", ");
		info.append(
			text("div", "text-p-base font-medium text-ink-gray-8 truncate", frappe.datetime.str_to_user(row.issue_date)),
			text("div", "text-p-sm text-ink-gray-5 truncate", [__(row.source), `${row.total_qty} ${__("pcs")}`].filter(Boolean).join(" · ")),
		);
		if (items) info.append(text("div", "text-p-sm text-ink-gray-5 truncate", items));
		item.append(info, text("span", "text-p-sm text-ink-gray-5 shrink-0", row.name));
		item.addEventListener("click", () => frappe.set_route("Form", ISSUE_DOCTYPE, row.name));
		return item;
	}

	// Back on a profile (e.g. from a request HR just approved, or an issue just submitted): the lists and
	// their statuses are read again
	function on_route() {
		const employee = employee_from_route();
		if (employee) reload(employee);
	}
	(function bind() {
		if (window.frappe?.router?.on) frappe.router.on("change", on_route);
		else setTimeout(bind, 50);
	})();

	// Clicks outside the profile island (the form's own tabs such as Profile or Personal, the page
	// header) show a different page section, so the panel closes and the sidebar goes back to that choice
	document.addEventListener("click", (event) => {
		if (!panel_open) return;
		const host = document.querySelector(".frappe-island");
		if (host && event.composedPath().includes(host)) return;
		hide_panel(true);
	}, true);

	// Vue re-renders the sidebar when sections change, which drops our item: add it back with a
	// fresh click handler, and keep its look in step with the panel
	function ensure() {
		const employee = employee_from_route();
		if (!employee) return;
		const root = find_profile_root();
		if (!root) return;
		const nav = desktop_nav(root);
		const assets = assets_button(nav);
		add_style(root);

		// Vue replaced the content column or dropped our panel: the panel is no longer showing
		if (
			panel_open &&
			(!open_column?.isConnected ||
				!open_column.classList.contains("alt-uf-on") ||
				!open_column.querySelector(":scope > .alt-uf-panel"))
		) panel_open = false;

		// Clicks on any Vue sidebar button leave the panel for that section. Listening on the root
		// (which Vue keeps) survives the sidebar being re-rendered.
		if (!root.__alt_uf_listening) {
			root.__alt_uf_listening = true;
			root.addEventListener("click", (event) => {
				const button = event.target.closest?.("button");
				if (!button) return;
				if (button.hasAttribute("data-alt-uf") || button.closest(".alt-uf-panel") || !panel_open) return;
				hide_panel(false);
				// Vue restyles a button only when its section changes, so the Assets button is restyled
				// by hand when it is clicked while this panel was showing
				if (button.textContent.trim().startsWith("Assets")) set_button_state(button, true);
			}, true);
		}

		let our_button = nav.querySelector(":scope > button[data-alt-uf]");
		if (!our_button) {
			our_button = document.createElement("button");
			our_button.type = "button";
			our_button.setAttribute("data-alt-uf", "");
			our_button.className = assets.className;
			our_button.append(shirt_icon(), text("span", "truncate leading-tighter", LABEL));
			assets.after(our_button);
			our_button.addEventListener("click", () => {
				const current = employee_from_route();
				const live_root = find_profile_root();
				const live_nav = live_root && desktop_nav(live_root);
				if (current && live_nav) show_panel(live_nav, current, true);
			});
		}

		set_button_state(our_button, panel_open);

		// the count comes from the same list the panel shows
		if (cache.employee === employee && cache.rows) {
			set_total(our_button, cache.rows.length);
		} else if (!loading || Date.now() - loading_since > 10000) {
			// a request that never answers is retried after 10 seconds
			loading = true;
			loading_since = Date.now();
			frappe.xcall(METHOD, { employee })
				.then((rows) => {
					cache = { employee, rows, requests: cache.employee === employee ? cache.requests : null };
					set_total(our_button, rows.length);
				})
				.catch(() => { })
				.finally(() => (loading = false));
		}
	}

	// The island mounts asynchronously and re-renders its sidebar, so keep checking
	setInterval(() => {
		try {
			ensure();
		} catch (e) {
			console.warn("Uniform profile item:", e);
		}
	}, 500);
})();
