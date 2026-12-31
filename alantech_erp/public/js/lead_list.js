// Lead list: the "Search records..." box also finds a Mobile No / WhatsApp, typed in any part of it,
// with or without spaces, hyphens or "+" (+971-50 / 050 / 971501234567 all find the same lead).
// alantech_branding listSearch.js reads these settings: alt_search_fields are searched with "contains";
// a typed phone number is searched without separators in alt_search_digit_fields (Lead.mobile_search,
// a digits-only copy of both numbers filled on save: setup/lead_numbering_and_search.py).
// Loaded through doctype_list_js in hooks.py.

(() => {
	const settings = (frappe.listview_settings["Lead"] = frappe.listview_settings["Lead"] || {});
	settings.alt_search_fields = ["mobile_search"];
	// 12 columns: as wide as their values, the list scrolls sideways (alantech_branding listGrid.js)
	settings.alt_fit_columns = false;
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

	// right after the lead's name and organisation, as in the Zoho list: visible without scrolling the table
	const beside = ($row) => {
		const $company = $row.children('[data-fieldname="company_name"]').first();
		return $company.length ? $company : $row.find(".list-subject").first();
	};

	function add_headers(lv) {
		const $head = lv.$result.find(".list-row-head .level-left").first();
		if (!$head.length || $head.find(`.${COLUMNS}`).length) return;
		const head = (label) => $(`<div class="list-row-col ${COLUMNS}">${label}</div>`);
		const $title = beside($head);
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

		// the inactivity colours below wait for these cells
		lv.__alt_lead_cells = frappe.xcall(SUMMARY, { doctype: "Lead", names }).then((summary) => {
			rows.each(function () {
				const $row = $(this);
				const name = $row.find(".list-row-checkbox").data("name");
				const entry = summary[name];
				if (!entry || $row.find(`.${COLUMNS}`).length) return;
				const $left = $row.find(".level-left").first();
				const notesCell = cell("alt-lead-notes", notes(entry));
				const openCell = cell("alt-lead-open", chips(entry));
				const $title = beside($left);
				if ($title.length) $title.after(notesCell, openCell);
				else $left.append(notesCell, openCell);
			});
		}).catch(() => { }); // the list works without these columns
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

// Leads without recent tasks or activities (CRM Settings > Lead Inactivity, sales/lead_inactivity.py):
// an Inactive lead's row is red, one that is close to it is amber with the days that are left.
(() => {
	const STATE = "alantech_erp.sales.lead_inactivity.list_state";
	const CLASSES = { inactive: "alt-lead-inactive", warning: "alt-lead-warning" };
	const settings = (frappe.listview_settings["Lead"] = frappe.listview_settings["Lead"] || {});

	const indicator = settings.get_indicator;
	settings.get_indicator = function (doc) {
		// guess_colour has no colour for it
		if (doc.status === "Inactive") return [__("Inactive", null, "Lead"), "red", "status,=,Inactive"];
		return indicator
			? indicator.apply(this, arguments)
			: [__(doc.status, null, "Lead"), frappe.utils.guess_colour(doc.status), "status,=," + doc.status];
	};

	if (!document.getElementById("alt-lead-inactivity-css")) {
		const row = (cls) => `html body .page-container .frappe-list .result .list-row-container.${cls}`;
		const paint = (cls, rgb) =>
			`${row(cls)}{background-color:rgba(${rgb},.10)!important;box-shadow:inset 4px 0 0 rgb(${rgb})}`
			+ `${row(cls)}:hover{background-color:rgba(${rgb},.18)!important}`
			+ `${row(cls)}>.list-row{background-color:transparent!important}`
			// the checkbox cell that stays in place while the table scrolls (alantech_branding alantech_table.css)
			+ `${row(cls)}{--at-sticky-bg:rgba(${rgb},.10)!important}${row(cls)}:hover{--at-sticky-bg:rgba(${rgb},.18)!important}`;
		const style = document.createElement("style");
		style.id = "alt-lead-inactivity-css";
		style.textContent = paint(CLASSES.inactive, "220,38,38") + paint(CLASSES.warning, "245,158,11")
			// under the open activities, not beside them, so it is never cut off
			+ `html body .list-row .alt-lead-open-warning{display:flex!important;flex-direction:column;align-items:flex-start;justify-content:center;gap:3px}`
			+ `.alt-lead-days{flex:none;align-self:flex-start!important;margin:0!important;display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;white-space:nowrap;background:#f59e0b;color:#451a03}`;
		document.head.appendChild(style);
	}

	function paint_rows(lv) {
		const rows = {};
		lv.$result.find(".list-row-container").each(function () {
			const name = $(this).find(".list-row-checkbox").data("name");
			if (name) rows[name] = $(this);
		});
		const names = Object.keys(rows);
		if (!names.length) return;
		Promise.all([frappe.xcall(STATE, { names }), lv.__alt_lead_cells]).then(([states]) => {
			names.forEach((name) => {
				const $row = rows[name];
				const entry = states[name];
				$row.removeClass(Object.values(CLASSES).join(" ")).find(".alt-lead-days").remove();
				if (!entry) return;
				$row.addClass(CLASSES[entry.state]);
				if (entry.state !== "warning") return;
				const left = entry.days_left;
				const text = left < 1 ? __("Inactive at next check") : left === 1 ? __("1 day left") : __("{0} days left", [left]);
				const $cell = $row.find(".alt-lead-open").first().addClass("alt-lead-open-warning");
				$cell.children(".text-ink-gray-5").hide(); // "None"
				$(`<span class="alt-lead-days"></span>`)
					.text(text)
					.attr("title", __("No task or activity since {0}. The lead moves to Inactive when the days are over.", [frappe.datetime.str_to_user(entry.last)]))
					.appendTo($cell);
			});
		}).catch(() => { }); // the list works without the colours
	}

	function install() {
		const proto = frappe.views.ListView.prototype;
		if (proto.__alt_lead_inactivity) return;
		proto.__alt_lead_inactivity = true;
		const original = proto.render;
		proto.render = function () {
			const result = original.apply(this, arguments);
			if (this.doctype === "Lead" && this.view === "List") paint_rows(this);
			return result;
		};
	}

	if (window.frappe && frappe.views && frappe.views.ListView) install();
	else $(document).on("app_ready", install);
})();

// The columns of the Lead list until someone picks others (Columns menu / List Settings, a saved layout):
// Lead Name · Organisation Name · Notes · Open Activities (both above) · Status · Territory · Industry ·
// Enquiry/Description · ID · Mobile No · Email ID · Created On.
// Frappe's first column is the title, which ERPNext fills with the organisation; its status is always second.
(() => {
	const proto = frappe.views?.ListView?.prototype;
	if (!proto || proto.__alt_lead_default_columns) return;
	proto.__alt_lead_default_columns = true;
	const { setup_columns } = proto;

	proto.setup_columns = async function (fields_override = null) {
		const out = await setup_columns.call(this, fields_override);
		if (this.doctype !== "Lead" || this.view !== "List") return out;
		const layout = this.list_filter?.active_layout_name;
		if (fields_override?.length || this.list_view_settings?.fields || (layout && layout !== "default_layout")) return out;
		const field = (type, fieldname, label) => {
			const df = frappe.meta.get_docfield("Lead", fieldname);
			return df && { type, df: { ...df, ...(label ? { label } : {}) } };
		};
		this.columns = [
			field("Subject", "lead_name", __("Lead Name")),
			...this.columns.filter((col) => col.type === "Tag"),
			field("Field", "company_name", __("Organisation Name")),
			{ type: "Status" },
			field("Field", "territory"),
			field("Field", "industry"),
			field("Field", "enquiry_description"),
			{ type: "Field", df: { fieldname: "name", label: __("ID") } },
			field("Field", "mobile_no", __("Mobile No")),
			field("Field", "email_id", __("Email ID")),
			{ type: "Field", df: { fieldname: "creation", label: __("Created On"), fieldtype: "Date" } },
		].filter(Boolean);
		await this.ensure_column_fields_fetched();
		return out;
	};
})();
