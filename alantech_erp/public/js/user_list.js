// User list: Status is the form's Enabled field, "Enabled" or "Disabled".
// Users whose role may edit users (System Manager, HR Manager, HR User, Managing Director: the same rule
// as the form's Enabled switch) get a switch on each row; everyone else sees the badge only.
// The switch saves the User document, so the form's rules run (sessions ended, notifications off) and the
// form shows the new value. The server refuses anyone else (setup/user_management.py, user_validate).
// Employee Number is the form's field (Basic Info), "—" when empty.
// Extends Frappe's own settings (core/doctype/user/user_list.js). Loaded through doctype_list_js in hooks.py.
(() => {
	const DT = "User";
	const settings = (frappe.listview_settings[DT] ||= {});
	// status of rows that come without the Enabled field ("select" permission only)
	const known = {};
	const known_numbers = {}; // the same for Employee Number

	if (!document.getElementById("alt-user-switch-style")) {
		const style = document.createElement("style");
		style.id = "alt-user-switch-style";
		style.textContent = `
.alt-user-status { display: inline-flex; align-items: center; gap: 8px; max-width: 100%; }
.alt-user-switch { position: relative; flex: none; width: 34px; height: 20px; padding: 0; border: 0;
  border-radius: 999px; background: var(--gray-400, #c7c7c7); cursor: pointer; transition: background .15s; }
.alt-user-switch::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px;
  border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.2); transition: transform .15s; }
.alt-user-switch[aria-checked="true"] { background: var(--green-500, #22a06b); }
.alt-user-switch[aria-checked="true"]::after { transform: translateX(14px); }
.alt-user-switch:focus-visible { outline: 2px solid var(--green-500, #22a06b); outline-offset: 2px; }
.frappe-list .list-row-col[data-fieldname="alt_employee_number"] .alt-dash { color: var(--text-light, #94a3b8); }
.alt-user-switch[disabled] { cursor: default; opacity: .6; }
`;
		document.head.appendChild(style);
	}

	const can_edit_users = () =>
		(frappe.get_meta(DT)?.permissions || []).some(
			(perm) => perm.permlevel >= 1 && perm.write && frappe.user_roles.includes(perm.role)
		);

	// no switch on your own row (disabling yourself logs you out at once) or on the standard users
	const has_switch = (doc) =>
		doc.enabled !== undefined &&
		![frappe.session.user, "Administrator", "Guest"].includes(doc.name) &&
		can_edit_users();

	settings.get_indicator = (doc) => {
		const enabled = doc.enabled ?? known[doc.name];
		if (enabled === undefined) return ["…", "gray", ""]; // being fetched, see load_missing
		return cint(enabled)
			? [__("Enabled"), "green", "enabled,=,1"]
			: [__("Disabled"), "gray", "enabled,=,0"];
	};

	// Frappe's default "enabled = 1" filter would hide every Disabled user, and a user just disabled
	settings.filters = (settings.filters || []).filter((f) => f[0] !== "enabled");

	const status_html = (doc, badge) => {
		const enabled = !!cint(doc.enabled);
		return `<span class="alt-user-status">
			<button type="button" role="switch" class="alt-user-switch" aria-checked="${enabled}"
				data-name="${frappe.utils.escape_html(doc.name)}"
				aria-label="${frappe.utils.escape_html(__("Enable {0}", [doc.full_name || doc.name]))}"
				title="${enabled ? __("Click to disable") : __("Click to enable")}"></button>${badge}</span>`;
	};

	settings.formatters = settings.formatters || {};
	settings.formatters.alt_employee_number = (value, df, doc) => {
		const number = doc.alt_employee_number === undefined ? known_numbers[doc.name] : doc.alt_employee_number;
		if (number === undefined) return "…"; // being fetched, see load_missing_numbers
		if (!number) return '<span class="alt-dash">—</span>';
		// same markup as Frappe's own Data column: a click filters the list by the value
		const text = frappe.utils.escape_html(number);
		return `<span class="ellipsis" title="${__(df.label)}: ${text}">
			<a class="filterable ellipsis" data-filter="alt_employee_number,=,${text}">${text}</a></span>`;
	};

	const load_missing_numbers = (list) => {
		const names = (list.data || []).filter((d) => d.alt_employee_number === undefined).map((d) => d.name);
		if (!names.length) return;
		frappe
			.xcall("alantech_erp.setup.user_management.get_user_employee_numbers", { names })
			.then((numbers) => {
				const changed = names.filter((n) => n in numbers && known_numbers[n] !== numbers[n]);
				Object.assign(known_numbers, numbers);
				if (changed.length) list.render_list();
			});
	};

	const load_missing = (list) => {
		const names = (list.data || []).filter((d) => d.enabled === undefined).map((d) => d.name);
		if (!names.length) return;
		frappe
			.xcall("alantech_erp.setup.user_management.get_user_status", { names })
			.then((status) => {
				const changed = names.filter((n) => n in status && known[n] !== status[n]);
				Object.assign(known, status);
				if (changed.length) list.render_list();
			});
	};

	const onload = settings.onload;
	settings.onload = function (list) {
		onload?.call(this, list);

		const get_indicator_html = list.get_indicator_html;
		list.get_indicator_html = function (doc, ...args) {
			const badge = get_indicator_html.call(this, doc, ...args);
			return has_switch(doc) ? status_html(doc, badge) : badge;
		};

		const render = list.render;
		list.render = function (...args) {
			const out = render.apply(this, args);
			load_missing(this);
			load_missing_numbers(this);
			return out;
		};
	};

	const set_status = (btn) => {
		const name = btn.dataset.name;
		const enabled = btn.getAttribute("aria-checked") === "true" ? 0 : 1;
		btn.disabled = true;
		frappe.db
			.set_value(DT, name, "enabled", enabled)
			.then(() => {
				// a form opened earlier must not show the old value (also without a socket connection)
				const doc = locals[DT]?.[name];
				if (doc?.__unsaved) doc.__needs_refresh = true;
				else if (doc) frappe.model.remove_from_locals(DT, name);

				const list = window.cur_list?.doctype === DT ? cur_list : null;
				const row = list?.data?.find((d) => d.name === name);
				if (row) {
					row.enabled = enabled;
					document.querySelectorAll(".alt-user-switch").forEach((el) => {
						if (el.dataset.name !== name) return;
						el.closest(".alt-user-status").outerHTML = list.get_indicator_html(row);
					});
				}
				frappe.show_alert(
					{ message: enabled ? __("{0} enabled", [name]) : __("{0} disabled", [name]), indicator: "green" },
					3
				);
			})
			// refused: Frappe shows the reason, the switch stays as it was
			.catch(() => (btn.disabled = false));
	};

	// capture phase: runs before the list's row click, which would open the user
	if (!window.__alt_user_switch_bound) {
		window.__alt_user_switch_bound = true;
		document.addEventListener(
			"click",
			(e) => {
				const btn = e.target.closest?.(".alt-user-switch");
				if (!btn) return;
				e.preventDefault();
				e.stopPropagation();
				if (!btn.disabled) set_status(btn);
			},
			true
		);
	}
})();
