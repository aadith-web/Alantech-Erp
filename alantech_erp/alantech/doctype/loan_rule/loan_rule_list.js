// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

// Enabled can be switched straight from the list (ClickUp 14yr2e58wy5). Frappe renders a Check
// column as a disabled checkbox inside a filter link, so the pointer showed but a click did nothing.
// The toggle saves the rule (all Loan Rule validations run) and refreshes the row and its status.
//
// The list design (alantech_branding alantech_table.css) draws every row checkbox as a switch with
// `pointer-events: none`, so clicks never reached this one and the switch looked locked. The rule
// below takes clicks again for this switch only: same selector plus its class, so it wins without
// !important (as list_check_toggle.js does for its own switches).
(() => {
	if (document.getElementById("alt-loan-rule-toggle-style")) return;
	const style = document.createElement("style");
	style.id = "alt-loan-rule-toggle-style";
	style.textContent = `
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).loan-rule-enabled-toggle {
  pointer-events: auto;
  cursor: pointer;
  transition: background-color .15s, background-position .15s;
}
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).loan-rule-enabled-toggle.is-busy {
  cursor: progress;
  opacity: .6;
}
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).loan-rule-enabled-toggle:focus-visible {
  outline: 2px solid var(--at-primary, #2490ef);
  outline-offset: 2px;
}`;
	document.head.appendChild(style);
})();

frappe.listview_settings["Loan Rule"] = {
	add_fields: ["enabled"],

	formatters: {
		enabled(value, df, doc) {
			// always clickable: the server checks permission on save and the box is put back on failure
			const title = value ? __("Click to disable this rule") : __("Click to enable this rule");
			return `<input type="checkbox" class="loan-rule-enabled-toggle" role="switch"
				data-name="${frappe.utils.escape_html(doc.name)}"
				title="${title}" aria-label="${__("Enabled")}"
				aria-checked="${value ? "true" : "false"}"
				${value ? "checked" : ""}>`;
		},
	},

	onload(listview) {
		listview.$result.on("click", ".loan-rule-enabled-toggle", (e) => {
			// keep the row from opening the form
			e.stopPropagation();
			// a click while the last change is saving: ignored (the switch keeps taking clicks,
			// so it never falls through to the row)
			if (e.currentTarget.classList.contains("is-busy")) e.preventDefault();
		});
		listview.$result.on("change", ".loan-rule-enabled-toggle", (e) => {
			const $box = $(e.currentTarget);
			const name = $box.attr("data-name");
			const enabled = $box.prop("checked") ? 1 : 0;
			// the switch's own state (title, aria), so it is right even when the row is not redrawn
			const set_state = (on) =>
				$box
					.prop("checked", !!on)
					.attr("aria-checked", on ? "true" : "false")
					.attr("title", on ? __("Click to disable this rule") : __("Click to enable this rule"));

			$box.addClass("is-busy"); // no second change while saving
			frappe
				.xcall("frappe.client.set_value", {
					doctype: "Loan Rule",
					name,
					fieldname: "enabled",
					value: enabled,
				})
				.then(() => {
					set_state(enabled);
					const row = (listview.data || []).find((d) => d.name === name);
					if (row) row.enabled = enabled;
					frappe.show_alert({
						message: enabled
							? __("Loan Rule {0} enabled", [frappe.utils.escape_html(name).bold()])
							: __("Loan Rule {0} disabled", [frappe.utils.escape_html(name).bold()]),
						indicator: enabled ? "green" : "orange",
					});
					// Frappe skips a refresh with the same arguments within 3 s (no_change), e.g.
					// after the save's own realtime list update: clear that so the Status column
					// is redrawn too
					listview.last_args = null;
					listview.refresh();
				})
				.catch(() => {
					// validation or permission error: put the switch back as it was
					set_state(!enabled);
				})
				.finally(() => {
					// ready again, also when the refresh is skipped and the row is not redrawn
					$box.removeClass("is-busy");
				});
		});
	},
};
