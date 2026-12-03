// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

// Enabled can be switched straight from the list (ClickUp 14yr2e58wy5). Frappe renders a Check
// column as a disabled checkbox inside a filter link, so the pointer showed but a click did nothing.
// The toggle saves the rule (all Loan Rule validations run) and refreshes the row and its status.
frappe.listview_settings["Loan Rule"] = {
	add_fields: ["enabled"],

	formatters: {
		enabled(value, df, doc) {
			const can_write = frappe.model.can_write("Loan Rule");
			const title = !can_write
				? __("You are not allowed to change this rule")
				: value
				? __("Click to disable this rule")
				: __("Click to enable this rule");
			return `<input type="checkbox" class="loan-rule-enabled-toggle"
				data-name="${frappe.utils.escape_html(doc.name)}"
				title="${title}"
				style="cursor: ${can_write ? "pointer" : "not-allowed"}; margin: 0;"
				${value ? "checked" : ""} ${can_write ? "" : "disabled"}>`;
		},
	},

	onload(listview) {
		listview.$result.on("click", ".loan-rule-enabled-toggle", (e) => {
			// keep the row from opening the form
			e.stopPropagation();
		});
		listview.$result.on("change", ".loan-rule-enabled-toggle", (e) => {
			const $box = $(e.currentTarget);
			const name = $box.attr("data-name");
			const enabled = $box.prop("checked") ? 1 : 0;
			$box.prop("disabled", true);
			frappe
				.xcall("frappe.client.set_value", {
					doctype: "Loan Rule",
					name,
					fieldname: "enabled",
					value: enabled,
				})
				.then(() => {
					frappe.show_alert({
						message: enabled
							? __("Loan Rule {0} enabled", [name.bold()])
							: __("Loan Rule {0} disabled", [name.bold()]),
						indicator: enabled ? "green" : "orange",
					});
					listview.refresh();
				})
				.catch(() => {
					// validation failed: put the box back as it was
					$box.prop("checked", !enabled).prop("disabled", false);
				});
		});
	},
};
