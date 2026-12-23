// Lead list: the "Search records..." box also finds a Mobile No / WhatsApp, typed in any part of it,
// with or without spaces, hyphens or "+" (+971-50 / 050 / 971501234567 all find the same lead).
// alantech_branding listSearch.js reads these settings: alt_search_fields are searched with "contains";
// a typed phone number is searched without separators in alt_search_digit_fields (Lead.mobile_search,
// a digits-only copy of both numbers filled on save: setup/lead_numbering_and_search.py).
// Loaded through doctype_list_js in hooks.py.

(() => {
	const settings = (frappe.listview_settings["Lead"] = frappe.listview_settings["Lead"] || {});
	settings.alt_search_fields = ["mobile_search"];
	settings.alt_search_digit_fields = ["mobile_search"];
	settings.alt_search_placeholder = __("Search by name, ID, mobile no...");
})();

// Lead list columns "Notes" and "Open Activities" (like the Zoho Leads list): the number of notes, and
// the open activities with the next due date (red when overdue, orange when due today). One server call
// per list page (sales/activity.py list_summary); each user sees the activities they may see.
(() => {
	const SUMMARY = "alantech_erp.sales.activity.list_summary";
	const COLUMNS = "alt-lead-columns";

	const cell = (cls, html) => {
		const el = document.createElement("div");
		el.className = `list-row-col ${COLUMNS} ${cls}`;
		el.innerHTML = html;
		return el;
	};

	// Colour by how urgent the next open item is: overdue red, due today amber, later blue
	const TONES = {
		overdue: { bg: "#fde8e8", fg: "#b91c1c", dot: "#dc2626" },
		today: { bg: "#fff4e0", fg: "#b45309", dot: "#d97706" },
		later: { bg: "#e7f1fd", fg: "#1d5fb8", dot: "#2490ef" },
	};
	const TYPE_LABEL = { Task: __("Task"), Call: __("Call"), Meeting: __("Meeting") };

	// Up to two open items (the earliest task and the earliest event, or the two next of them), then "+n"
	const SHOWN = 2;
	const chips = (entry) => {
		if (!entry.open || !entry.items || !entry.items.length) return `<span class="text-ink-gray-5">${__("None")}</span>`;
		const today = frappe.datetime.get_today();
		const parts = entry.items.slice(0, SHOWN).map((item) => {
			const due = item.due;
			const tone = TONES[due < today ? "overdue" : due === today ? "today" : "later"];
			const when = due === today ? __("Today") : frappe.datetime.str_to_user(due);
			const kind = TYPE_LABEL[item.type] || __(item.type || "Task");
			const time = item.time ? ` ${item.time}` : "";
			const title = frappe.utils.escape_html(item.subject || "");
			return `<span title="${title}" style="display:inline-flex;align-items:center;gap:6px;white-space:nowrap;font-size:11px;padding:2px 8px;border-radius:999px;background:${tone.bg};color:${tone.fg}">`
				+ `<span style="width:6px;height:6px;border-radius:50%;background:${tone.dot}"></span>`
				+ `${frappe.utils.escape_html(kind)} · ${when}${time}</span>`;
		});
		const more = entry.open > parts.length ? ` <span class="text-ink-gray-5">+${entry.open - parts.length}</span>` : "";
		return `<span style="display:inline-flex;align-items:center;gap:4px;flex-wrap:wrap">${parts.join("")}${more}</span>`;
	};

	const notes = (entry) => (entry.notes
		? `<span class="text-ink-gray-7">${frappe.utils.icon("small-message", "sm")} ${entry.notes}</span>`
		: `<span class="text-ink-gray-4">–</span>`);

	function add_headers(lv) {
		const $head = lv.$result.find(".list-row-head .level-left").first();
		if (!$head.length || $head.find(`.${COLUMNS}`).length) return;
		// right after the lead name, as in the Zoho list: visible without scrolling the table
		const head = (label) => $(`<div class="list-row-col ${COLUMNS}">${label}</div>`);
		const $title = $head.find(".list-subject").first();
		if ($title.length) $title.after(head(__("Notes")), head(__("Open Activities")));
		else $head.append(head(__("Notes")), head(__("Open Activities")));
	}

	function fill_rows(lv) {
		const rows = lv.$result.find(".list-row").not(".list-row-head").filter(function () {
			return !$(this).find(`.${COLUMNS}`).length;
		});
		if (!rows.length) return;
		const names = rows.map(function () {
			return $(this).find(".list-row-checkbox").data("name");
		}).get().filter(Boolean);
		if (!names.length) return;

		frappe.xcall(SUMMARY, { doctype: "Lead", names }).then((summary) => {
			rows.each(function () {
				const $row = $(this);
				const name = $row.find(".list-row-checkbox").data("name");
				const entry = summary[name];
				if (!entry || $row.find(`.${COLUMNS}`).length) return;
				const $left = $row.find(".level-left").first();
				const notesCell = cell("alt-lead-notes", notes(entry));
				const openCell = cell("alt-lead-open", chips(entry));
				const $title = $left.find(".list-subject").first();
				if ($title.length) $title.after(notesCell, openCell);
				else $left.append(notesCell, openCell);
			});
		}).catch(() => {}); // the list works without these columns
	}

	// This script is loaded when the Lead list opens (doctype_list_js), after app_ready has fired, so the
	// render hook is installed at once when the list view class exists, and on app_ready otherwise.
	function install() {
		const proto = frappe.views.ListView.prototype;
		if (proto.__alt_lead_columns) return;
		proto.__alt_lead_columns = true;
		const original = proto.render;
		proto.render = function () {
			const result = original.apply(this, arguments);
			if (this.doctype === "Lead" && this.view === "List") {
				try {
					add_headers(this);
					fill_rows(this);
				} catch (e) {
					console.error("Lead activity columns:", e);
				}
			}
			return result;
		};
	}

	if (window.frappe && frappe.views && frappe.views.ListView) install();
	else $(document).on("app_ready", install);
})();
