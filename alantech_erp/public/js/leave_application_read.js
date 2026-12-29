// Leave Application: rows an Admin / HR user has not opened yet are blue in the list; opening the
// application marks it read for that user only (setup/leave_read_status.py). Status badges, status
// cards and the application itself are not touched.
// Loaded with both the form and the list (hooks.py doctype_js, doctype_list_js).
(() => {
	const DT = "Leave Application";
	const API = "alantech_erp.setup.leave_read_status.";
	const UNREAD = "alt-leave-unread";
	const READER_ROLES = ["System Manager", "HR Manager", "HR User", "HR Executive"]; // READER_ROLES in the .py

	const is_reader = () =>
		frappe.session.user === "Administrator" || READER_ROLES.some((r) => frappe.user_roles.includes(r));

	// shared by the two times this file is loaded
	const state = (window.__alt_leave_read ||= { unread: new Set(), opened: new Set(), bound: false });

	const name_of = (row) => row.querySelector(".list-row-checkbox")?.dataset.name;

	/* ---------------------------------------------------------------- form */

	if (!state.bound) {
		state.bound = true;
		$(document).on("form-refresh", (e, frm) => {
			if (frm?.doctype !== DT || frm.is_new() || !is_reader()) return;
			const name = frm.doc.name;
			if (state.opened.has(name)) return;
			state.opened.add(name);
			state.unread.delete(name);
			// the list behind is often shown again as it was, without a new render
			document.querySelectorAll(`.${UNREAD}`).forEach((row) => {
				if (name_of(row) === name) row.classList.remove(UNREAD);
			});
			frappe.xcall(API + "mark_read", { name }).catch(() => state.opened.delete(name));
		});
	}

	/* ---------------------------------------------------------------- list */

	const paint = (list) =>
		list.$result.find(".list-row-container").each((_, row) => {
			const name = name_of(row);
			if (name) row.classList.toggle(UNREAD, state.unread.has(name));
		});

	function sync(list) {
		const names = (list.data || []).map((d) => d.name);
		if (!names.length) return;
		const seq = (list.__alt_unread_seq = (list.__alt_unread_seq || 0) + 1);
		frappe
			.xcall(API + "get_unread", { names })
			.then((unread) => {
				if (seq !== list.__alt_unread_seq) return; // a newer render has asked again
				// opened a moment ago: read, even if its mark_read is still on the way
				state.unread = new Set((unread || []).filter((n) => !state.opened.has(n)));
				paint(list);
			})
			.catch(() => {}); // the list itself still works
	}

	const settings = (frappe.listview_settings[DT] ||= {});
	if (!settings.__alt_leave_read) {
		settings.__alt_leave_read = true;
		const onload = settings.onload;
		settings.onload = function (list) {
			onload?.apply(this, arguments);
			if (!is_reader() || !list.render_list || !list.get_list_row_html) return;

			// every render: refresh, paging and realtime updates (those skip settings.refresh)
			const render_list = list.render_list;
			list.render_list = function () {
				const out = render_list.apply(this, arguments);
				sync(this);
				return out;
			};
			// known unread rows are blue from the start, also rows built while scrolling a long list
			const row_html = list.get_list_row_html;
			list.get_list_row_html = function (doc) {
				const html = row_html.apply(this, arguments);
				return state.unread.has(doc.name)
					? html.replace('class="list-row-container', `class="${UNREAD} list-row-container`)
					: html;
			};
		};
	}

	if (!document.getElementById("alt-leave-read-style")) {
		const row = `html body .page-container .frappe-list .${UNREAD} .list-row`;
		$("<style id='alt-leave-read-style'>")
			.text(
				`.${UNREAD}{--alt-unread:#0375d3}
				[data-theme="dark"] .${UNREAD}{--alt-unread:#6cb8ff}
				${row} :is(.list-row-col,.list-subject a,.list-subject .ellipsis,.filterable,.at-subj__id,.level-right,.list-row-activity,.frappe-timestamp):not(.es-badge,.es-badge *,.indicator-pill,.indicator-pill *){color:var(--alt-unread) !important}`
			)
			.appendTo(document.head);
	}
})();
