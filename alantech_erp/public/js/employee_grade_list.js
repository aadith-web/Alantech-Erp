// Employee Grade list (ClickUp 14yr2e597h6): a delete icon on each row. It asks "Are you sure you want
// to delete this row?" and deletes that grade; a grade still in use (e.g. on an Employee) is refused
// by the server with its usual "linked with" message. Shown only to users who may delete grades.
// Employee Category, Minimum Gross and Maximum Gross are list columns and filters through their
// fields (setup/employee_grade.py CUSTOM_FIELDS). ClickUp 14yr2e59611: the deleted row leaves the
// list at once.
(() => {
	const DT = "Employee Grade";
	const TRASH =
		'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>';

	const settings = (frappe.listview_settings[DT] ||= {});
	settings.button = {
		show: () => frappe.model.can_delete(DT),
		get_label: () => `<span class="alt-grade-del">${TRASH}</span>`,
		get_description: () => __("Delete this grade"),
		action(doc) {
			frappe.confirm(__("Are you sure you want to delete this row?"), () =>
				frappe
					.call({
						method: "frappe.client.delete",
						args: { doctype: DT, name: doc.name },
						freeze: true,
						freeze_message: __("Deleting {0}...", [doc.name]),
					})
					.then((r) => {
						if (r.exc) return;
						frappe.model.delete_from_locals(DT, doc.name);
						frappe.show_alert({ message: __("Employee Grade {0} deleted", [doc.name]), indicator: "green" }, 4);
						const list = window.cur_list?.doctype === DT ? cur_list : null;
						if (!list) return;
						// the row goes at once: a refresh() while the list is still reloading (e.g. its
						// realtime update) is skipped and kept the deleted row (ClickUp 14yr2e59611)
						list.data = (list.data || []).filter((d) => d.name !== doc.name);
						list.render();
						list.refresh();
					})
			);
		},
	};

	if (!document.getElementById("alt-grade-list-style")) {
		$("<style id='alt-grade-list-style'>")
			.text(
				`.list-row-col .btn-action:has(.alt-grade-del){border:none;background:transparent;box-shadow:none;color:var(--text-muted);padding:2px 6px}
				.list-row-col .btn-action:has(.alt-grade-del):hover{color:var(--red-600,#dc2626);background:var(--red-50,#fef2f2)}`
			)
			.appendTo(document.head);
	}
})();
