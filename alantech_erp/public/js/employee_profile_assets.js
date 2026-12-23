// Employee profile (HRMS employee_profile.vue, an island with an open shadow root) > Assets.
// HRMS shows the assets held and the requests under way. Below them this adds:
//   Request History   handed over (with a Return Request button), cancelled, withdrawn, rejected
//   Returned History  the assets given back, from when to when
// and a Return Request button on the assets held when HR looks at an employee's profile (the employee has
// HRMS's own Return button). HRMS is not changed: the parts are added to the rendered section, which Vue
// drops and draws again when another section is opened. Server: setup/employee_asset_history.py.
(() => {
	if (window.__alt_profile_assets) return;
	window.__alt_profile_assets = true;

	const API = "alantech_erp.setup.employee_asset_history";
	const REQUEST = "Asset Request";
	const CSS = `
		.alt-pa { display: flex; flex-direction: column; gap: 48px; }
		.alt-pa__list { border: 1px solid var(--outline-gray-1, #e5e7eb); border-radius: 12px; padding: 4px; }
		.alt-pa__row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 12px; padding: 10px 12px; }
		.alt-pa__row + .alt-pa__row { border-top: 1px solid var(--outline-gray-1, #e5e7eb); }
		.alt-pa__main { flex: 1 1 220px; min-width: 0; }
		.alt-pa__line { margin-top: 2px; overflow-wrap: anywhere; }
		.alt-pa__link { color: var(--atb-text, #2478a8); cursor: pointer; }
		.alt-pa__link:hover { text-decoration: underline; }
		.alt-pa__badge { flex: none; padding: 2px 8px; border-radius: 999px; font-size: 12px; line-height: 18px; white-space: nowrap; }
		.alt-pa__badge--green { background: #e4f5e9; color: #16794c; }
		.alt-pa__badge--red { background: #ffe7e7; color: #b52a2a; }
		.alt-pa__badge--gray { background: #edf0f5; color: #525c6b; }
		.alt-pa__badge--amber { background: #fff3dc; color: #945b09; }
		.alt-pa__btn { flex: none; height: 28px; padding: 0 10px; border: 1px solid var(--atb-sec-line, #d5dbe3); border-radius: 8px;
			background: var(--atb-sec-bg, transparent); color: var(--atb-sec-ink, inherit); font-size: 13px; font-weight: 500; white-space: nowrap; }
		.alt-pa__btn:hover { border-color: var(--atb-sec-line-hover, #258db6); color: var(--atb-sec-ink-hover, #258db6); }
		.alt-pa__btn:focus-visible { outline: 2px solid var(--atb-focus, #258db6); outline-offset: 2px; }`;

	let asked = { key: null, at: 0 }; // the last call, so a failing one is not repeated every half second

	function el(tag, cls, value) {
		const node = document.createElement(tag);
		if (cls) node.className = cls;
		if (value !== undefined) node.textContent = value ?? "";
		return node;
	}

	const day = (value) => (value ? frappe.datetime.str_to_user(String(value).split(" ")[0]) : "");

	// The Assets section: a .space-y-12 whose first heading is "Assets" (renamed once found)
	function find_section() {
		for (const host of document.querySelectorAll(".frappe-island")) {
			const root = host.shadowRoot;
			if (!root) continue;
			for (const box of root.querySelectorAll(".space-y-12")) {
				const title = box.querySelector(":scope > section > .mb-2 > h2");
				if (title && (title.hasAttribute("data-alt-pa") || title.textContent.trim() === __("Assets"))) {
					return { root, box, title };
				}
			}
		}
		return null;
	}

	// The employee shown: the form's record, /employee-profile/<name>, or the signed-in user's own
	function employee_shown() {
		const route = frappe.get_route ? frappe.get_route() : [];
		if (route[0] === "Form" && route[1] === "Employee" && route[2]) return route[2];
		if (route[0] === "employee-profile") return route[1] || own_employee();
		const path = window.location.pathname;
		const at = path.match(/\/employee\/([^/]+)/);
		return at ? decodeURIComponent(at[1]) : null;
	}

	let own = null;
	function own_employee() {
		if (own === null) {
			own = "";
			frappe.db
				.get_value("Employee", { user_id: frappe.session.user, status: "Active" }, "name")
				.then((r) => (own = r.message?.name || ""));
		}
		return own || null;
	}

	// HRMS's row of an asset, by the asset's ID beside the tag icon
	function row_of(box, asset) {
		const tag = [...box.querySelectorAll(":scope > section .lucide-tag")].find(
			(icon) => icon.parentElement.textContent.trim() === asset,
		);
		return tag ? tag.closest(".col-span-full") : null;
	}

	function return_button(box, data, asset, asset_name) {
		const button = el("button", "alt-pa__btn", __("Return Request"));
		button.type = "button";
		button.setAttribute("aria-label", __("Return Request for {0}", [asset_name || asset]));
		button.addEventListener("click", () => {
			if (data.is_self) {
				// HRMS's own Return button opens its form and keeps its lists in step
				const own_button = [...(row_of(box, asset)?.querySelectorAll("button") || [])].find(
					(b) => b.textContent.trim() === __("Return"),
				);
				if (own_button) own_button.click();
				return;
			}
			ask_return(data.employee, asset, asset_name);
		});
		return button;
	}

	function ask_return(employee, asset, asset_name) {
		const dialog = new frappe.ui.Dialog({
			title: __("Return {0}", [asset_name || asset]),
			fields: [{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") }],
			primary_action_label: __("Create Return Request"),
			primary_action({ reason }) {
				dialog.disable_primary_action();
				frappe
					.xcall(`${API}.create_return_request`, { employee, asset, reason })
					.then((name) => {
						dialog.hide();
						// opens on the inspection: HR records the condition there and approves
						frappe.set_route("Form", REQUEST, name);
					})
					.catch(() => dialog.enable_primary_action());
			},
		});
		dialog.show();
	}

	function link(doctype, name) {
		if (!frappe.model.can_read(doctype)) return name; // an employee cannot open the handover
		const node = el("span", "alt-pa__link", name);
		node.setAttribute("role", "link");
		node.tabIndex = 0;
		const open = () => frappe.set_route("Form", doctype, name);
		node.addEventListener("click", open);
		node.addEventListener("keydown", (e) => e.key === "Enter" && open());
		return node;
	}

	function row(title, lines, badge, theme, actions = []) {
		const item = el("div", "alt-pa__row");
		const main = el("div", "alt-pa__main");
		main.append(el("div", "text-base text-ink-gray-8", title));
		for (const parts of lines.filter(Boolean)) {
			const line = el("div", "alt-pa__line text-sm text-ink-gray-5");
			[].concat(parts).filter(Boolean).forEach((part, i) => line.append(...(i ? [" · "] : []), part));
			main.append(line);
		}
		item.append(main, el("span", `alt-pa__badge alt-pa__badge--${theme}`, badge), ...actions);
		return item;
	}

	function section(title, rows, empty) {
		const part = el("section");
		const head = el("div", "mb-2 flex min-h-8 items-center gap-2");
		head.append(el("h2", "text-base-semibold text-ink-gray-9", title));
		part.append(head);
		if (!rows.length) {
			part.append(el("p", "text-base text-ink-gray-6", empty));
			return part;
		}
		head.append(el("span", "alt-pa__badge alt-pa__badge--gray", String(rows.length)));
		const list = el("div", "alt-pa__list");
		list.append(...rows);
		part.append(list);
		return part;
	}

	function request_rows(box, data) {
		const held = new Map(data.held.map((a) => [a.asset, a]));
		const rows = [];
		for (const r of data.requests) {
			const what = r.request_type === "Issue" ? r.asset_category : __("Return of {0}", [r.asset_name || r.asset]);
			const asked_on = [__("Asked on {0}", [day(r.creation)]), link(REQUEST, r.name)];
			if (r.state === "Handed Over") {
				for (const a of r.assets.length ? r.assets : [null]) {
					const now = a && held.get(a.asset);
					const given = a && [`${a.asset_name || a.asset} (${a.asset})`, __("handed over on {0}", [day(a.transaction_date)])];
					const actions = now && !now.open_return && data.can_return ? [return_button(box, data, a.asset, a.asset_name)] : [];
					const [badge, theme] = now?.open_return
						? [__("Return requested"), "amber"]
						: a && !now
						? [__("Approved, returned"), "gray"]
						: [__("Approved, handed over"), "green"];
					rows.push(row(what, [given, asked_on], badge, theme, actions));
				}
				continue;
			}
			const done = {
				Cancelled: [__("Cancelled"), "red", __("Cancelled by {0} on {1}", [r.by, day(r.modified)])],
				Withdrawn: [__("Withdrawn"), "gray", __("Withdrawn by {0} on {1}", [r.by, day(r.modified)])],
				Rejected: [__("Rejected"), "red", __("Rejected by {0} on {1}", [r.by, day(r.modified)])],
			}[r.state];
			rows.push(row(what, [done[2], r.state === "Rejected" && r.rejection_reason, asked_on], done[0], done[1]));
		}
		return rows;
	}

	function returned_rows(data) {
		return data.returned.map((r) =>
			row(
				r.qty > 1 ? __("{0} (Qty {1})", [r.asset_name, r.qty]) : r.asset_name,
				[
					[r.asset, r.issued_on ? `${day(r.issued_on)} – ${day(r.returned_on)}` : __("Returned on {0}", [day(r.returned_on)])],
					[r.to_employee_name && __("Given to {0}", [r.to_employee_name]), link(r.document_type, r.document), r.request && link(REQUEST, r.request)],
				],
				r.condition === "Damaged" ? __("Returned damaged") : r.to_employee ? __("Transferred") : __("Returned"),
				r.condition === "Damaged" ? "red" : "gray",
			),
		);
	}

	// HR on an employee's profile: Return Request on each asset held without an open or approved return
	function hr_buttons(box, data) {
		if (!data.can_return || data.is_self) return;
		for (const { asset, open_return } of data.held) {
			const line = row_of(box, asset);
			if (!line || open_return || line.querySelector("button")) continue;
			const name = line.querySelector(".truncate")?.textContent.trim();
			(line.querySelector(":scope > .gap-1") || line).append(return_button(box, data, asset, name));
		}
	}

	function draw(found, data) {
		const { root, box } = found;
		if (!root.querySelector("style[data-alt-pa]")) {
			const style = el("style", null, CSS);
			style.setAttribute("data-alt-pa", "");
			root.append(style);
		}
		const panel = el("div", "alt-pa");
		panel.append(
			section(__("Request History"), request_rows(box, data), __("No past requests")),
			section(__("Returned History"), returned_rows(data), __("No assets returned yet")),
		);
		box.querySelector(":scope > .alt-pa")?.remove();
		box.append(panel);
		hr_buttons(box, data);
	}

	function ensure() {
		const found = find_section();
		if (!found) return;
		const employee = employee_shown();
		if (!employee) return;
		const { box, title } = found;
		if (!title.hasAttribute("data-alt-pa")) {
			title.setAttribute("data-alt-pa", "");
			title.textContent = __("Assigned Assets");
		}
		for (const h2 of box.querySelectorAll(":scope > section > .mb-2 > h2:not([data-alt-pa])")) {
			if (h2.textContent.trim() !== __("Requested")) continue;
			h2.textContent = __("Requested Assets");
		}
		// HRMS's rows change after a request, a withdrawal or a review: the history is read again then
		const shown = [...box.querySelectorAll(":scope > section")]
			.map((s) => [...s.querySelectorAll(".col-span-full")].map((r) => r.querySelector(".min-w-0")?.textContent).join("|"))
			.join("||");
		const key = `${employee}::${shown}`;
		if (box.__alt_pa_key === key && box.querySelector(":scope > .alt-pa")) return;
		if (asked.key === key && Date.now() - asked.at < 10000 && asked.box === box) return;
		asked = { key, at: Date.now(), box };
		frappe
			.xcall(`${API}.get_asset_history`, { employee }, "GET", { silent: true })
			.then((data) => {
				if (!box.isConnected || asked.key !== key) return;
				box.__alt_pa_key = key;
				draw(found, { ...data, employee });
			})
			.catch(() => {});
	}

	// The island mounts asynchronously and draws its sections again, so keep checking
	setInterval(() => {
		try {
			ensure();
		} catch (e) {
			console.warn("Employee profile assets:", e);
		}
	}, 500);
})();
