// Gratuity Rule list: a Status column with an on/off switch on each row (on = enabled). Clicking it
// sets the rule's Disable field at once, without opening the rule. The column is the Disable field
// (property setter "Gratuity Rule-disable-in_list_view"), headed "Status" here so on means enabled.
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
.alt-gr-switch[aria-checked="true"] .alt-gr-switch__text { color: var(--text-color, #1f272e); }
.alt-gr-switch.is-busy { pointer-events: none; opacity: .6; }
`;
		document.head.appendChild(style);
	}

	const switch_html = (name, enabled) => `
		<button type="button" role="switch" class="alt-gr-switch" aria-checked="${enabled}"
			data-name="${frappe.utils.escape_html(name)}"
			title="${enabled ? __("Enabled: click to disable") : __("Disabled: click to enable")}"
			${frappe.model.can_write(DT) ? "" : "disabled"}>
			<span class="alt-gr-switch__track"></span>
			<span class="alt-gr-switch__text">${enabled ? __("Enabled") : __("Disabled")}</span>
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
				const enable = btn.getAttribute("aria-checked") !== "true";
				btn.classList.add("is-busy");
				frappe.db
					.set_value(DT, name, FIELD, enable ? 0 : 1)
					.then((r) => {
						if (!r || r.exc) return;
						const list = window.cur_list?.doctype === DT ? cur_list : null;
						const row = list?.data?.find((d) => d.name === name);
						if (row) row[FIELD] = enable ? 0 : 1;
						btn.outerHTML = switch_html(name, enable);
						frappe.show_alert(
							{ message: enable ? __("{0} enabled", [name]) : __("{0} disabled", [name]), indicator: "green" },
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
	settings.formatters[FIELD] = (value, df, doc) => switch_html(doc.name, !cint(value));

	const onload = settings.onload;
	settings.onload = function (list) {
		onload?.call(this, list);
		// header "Status" (not the field's "Disable"): a copy of the column's df, the form keeps its label
		const get_header_html = list.get_header_html;
		list.get_header_html = function (...args) {
			(this.columns || []).forEach((col) => {
				if (col.df?.fieldname === FIELD && col.df.label !== __("Status")) col.df = { ...col.df, label: __("Status") };
			});
			return get_header_html.apply(this, args);
		};
	};
})();
