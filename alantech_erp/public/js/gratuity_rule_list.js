// Gratuity Rule list: a Disable column with an on/off switch on each row, the same as the form's
// Disable switch (on = disabled). Clicking it sets the rule's Disable field at once, without opening
// the rule. The column is the Disable field (property setter "Gratuity Rule-disable-in_list_view").
// The column comes after Created On.
// The switch carries its state as screen-reader text: a cell without text gets the list's "—".
// Users who cannot edit Gratuity Rules see the switch but cannot click it.
// Loaded through doctype_list_js in hooks.py.
(() => {
	const DT = "Gratuity Rule";
	const FIELD = "disable";

	if (!document.getElementById("alt-gr-switch-style")) {
		const style = document.createElement("style");
		style.id = "alt-gr-switch-style";
		style.textContent = `
.alt-gr-switch { display: inline-flex; align-items: center; gap: 8px; padding: 0; border: 0;
  background: none; cursor: pointer; font-size: var(--text-sm, 13px); color: var(--text-muted, #6b7280); }
.alt-gr-switch[disabled] { cursor: default; opacity: .6; }
.alt-gr-switch__track { position: relative; width: 34px; height: 20px; border-radius: 999px;
  background: var(--gray-300, #d1d5db); transition: background .15s; flex: none; }
.alt-gr-switch__track::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px;
  border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.2); transition: transform .15s; }
.alt-gr-switch[aria-checked="true"] .alt-gr-switch__track { background: var(--green-500, #22a06b); }
.alt-gr-switch[aria-checked="true"] .alt-gr-switch__track::after { transform: translateX(14px); }
.alt-gr-switch .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.alt-gr-switch { position: relative; }
.alt-gr-switch.is-busy { pointer-events: none; opacity: .6; }
`;
		document.head.appendChild(style);
	}

	const switch_html = (name, disabled) => `
		<button type="button" role="switch" class="alt-gr-switch" aria-checked="${disabled}"
			aria-label="${__("Disable")}" data-name="${frappe.utils.escape_html(name)}"
			title="${disabled ? __("Disabled: click to enable") : __("Enabled: click to disable")}"
			${frappe.model.can_write(DT) ? "" : "disabled"}>
			<span class="alt-gr-switch__track"></span>
			<span class="sr-only">${disabled ? __("Disabled") : __("Enabled")}</span>
		</button>`;

	// capture phase: runs before the list's row click, which would open the rule
	if (!window.__alt_gr_switch_bound) {
		window.__alt_gr_switch_bound = true;
		document.addEventListener(
			"click",
			(e) => {
				const btn = e.target.closest?.(".alt-gr-switch");
				if (!btn) return;
				e.preventDefault();
				e.stopPropagation();
				if (btn.disabled || btn.classList.contains("is-busy")) return;
				const name = btn.dataset.name;
				const disable = btn.getAttribute("aria-checked") !== "true";
				btn.classList.add("is-busy");
				frappe.db
					.set_value(DT, name, FIELD, disable ? 1 : 0)
					.then((r) => {
						if (!r || r.exc) return;
						const list = window.cur_list?.doctype === DT ? cur_list : null;
						const row = list?.data?.find((d) => d.name === name);
						if (row) row[FIELD] = disable ? 1 : 0;
						btn.outerHTML = switch_html(name, disable);
						frappe.show_alert(
							{ message: disable ? __("{0} disabled", [name]) : __("{0} enabled", [name]), indicator: "green" },
							3
						);
					})
					.finally(() => btn.classList.remove("is-busy"));
			},
			true
		);
	}

	const settings = (frappe.listview_settings[DT] ||= {});
	settings.add_fields = [...new Set([...(settings.add_fields || []), FIELD])];
	settings.formatters = settings.formatters || {};
	settings.formatters[FIELD] = (value, df, doc) => switch_html(doc.name, !!cint(value));

	// Disable after Created On: that column is added last by the list design (alantech_branding
	// listDesign.js), after the field columns, so Disable is moved behind it each time columns are set
	const move_after_created = (columns) => {
		const i = (columns || []).findIndex((c) => c.df?.fieldname === FIELD);
		const created = (columns || []).findIndex((c) => c.df?.fieldname === "creation");
		if (i < 0 || created < 0 || i > created) return;
		columns.splice(created, 0, columns.splice(i, 1)[0]);
	};
	const onload = settings.onload;
	settings.onload = function (list) {
		onload?.call(this, list);
		const reorder = () => {
			move_after_created(list.columns);
			move_after_created(list.__atAllColumns); // Columns ▾ menu, same order
		};
		reorder(); // the header is drawn on the first refresh, after onload
		const setup_columns = list.setup_columns;
		list.setup_columns = async function (...args) {
			await setup_columns.apply(this, args);
			reorder();
		};
	};
})();
