// Employee list: upload a Document for an employee without opening the employee first.
// Loaded through doctype_list_js in hooks.py. Extends ERPNext's own Employee list settings
// (status colours, "Import Employees" button) instead of replacing them.

(() => {
	const DOC = "Document";
	const settings = (frappe.listview_settings["Employee"] = frappe.listview_settings["Employee"] || {});

	// 1. "Upload Document" button on the list toolbar + in the Actions menu for a selected row
	const erpnext_onload = settings.onload;
	settings.onload = function (listview) {
		if (erpnext_onload) erpnext_onload.call(this, listview);
		keep_department_tree_filter(listview);
		if (!frappe.model.can_create(DOC)) return;

		listview.page.add_inner_button(__("Upload Document"), () => {
			const selected = listview.get_checked_items(true);
			alt_upload_document(selected.length === 1 ? selected[0] : null);
		});

		listview.page.add_actions_menu_item(
			__("Upload Document"),
			() => {
				const selected = listview.get_checked_items(true);
				if (selected.length !== 1) {
					frappe.msgprint(__("Select one employee to upload a document for."));
					return;
				}
				alt_upload_document(selected[0]);
			},
			false
		);
	};

	// 2. Actions column (three-dot menu) on every row. The old per-row "Upload" button is removed;
	//    upload stays in the toolbar / Actions menu above and in this menu.
	settings.add_fields = Array.from(
		new Set([...(settings.add_fields || []), "employee_name", "company", "status"])
	);
	const erpnext_refresh = settings.refresh;
	settings.refresh = function (listview) {
		if (erpnext_refresh) erpnext_refresh.call(this, listview);
		alt_add_actions_column(listview);
	};

	let alt_actions_width = 90;

	function alt_set_actions_width(listview, w) {
		alt_actions_width = Math.max(60, Math.min(300, w));
		listview.$result
			.find(".alt-emp-actions, .alt-emp-actions-head")
			.css({ flex: `0 0 ${alt_actions_width}px`, width: alt_actions_width + "px" });
	}

	function alt_add_actions_column(listview) {
		// header cell + resize handle
		const $head = listview.$result.find(".list-row-head .level-left").first();
		if ($head.length && !$head.find(".alt-emp-actions-head").length) {
			$head.append(`<div class="list-row-col alt-emp-actions-head">${__("Actions")}</div>`);
		}
		const $h = listview.$result.find(".alt-emp-actions-head").first();
		if ($h.length && !$h.find(".alt-emp-resize").length) {
			$h.append('<span class="alt-emp-resize"></span>');
			$h.find(".alt-emp-resize").on("mousedown", function (e) {
				e.preventDefault();
				e.stopPropagation();
				const startX = e.pageX;
				const startW = $h.outerWidth();
				$(document)
					.on("mousemove.altres", (ev) =>
						alt_set_actions_width(listview, startW + ev.pageX - startX)
					)
					.on("mouseup.altres", () => $(document).off(".altres"));
			});
		}

		// one popup menu per row
		listview.$result.find(".list-row").not(".list-row-head").each(function () {
			const $row = $(this);
			if ($row.find(".alt-emp-actions").length) return;
			const name = $row.find(".list-row-checkbox").data("name");
			if (!name) return;

			const $cell = $(`
				<div class="list-row-col alt-emp-actions">
					<button type="button" class="btn btn-xs btn-default alt-emp-dots"
						aria-label="${__("Actions")}">&#8942;</button>
				</div>`);

			$cell.on("click", ".alt-emp-dots", function (e) {
				e.preventDefault();
				e.stopPropagation();
				const row = (listview.data || []).find((d) => d.name === name) || { name };
				window.alt_actions_popup(
					$(this),
					ALT_ROW_ITEMS.filter((item) => item.show(row)).map((item) => ({
						label: item.label,
						action: () => alt_row_action(item.act, name, listview),
					}))
				);
			});

			// keep the row click (open form) from firing on the cell
			$cell.on("click", (e) => e.stopPropagation());
			$row.find(".level-left").first().append($cell);
		});

		alt_set_actions_width(listview, alt_actions_width);
	}

	// Row menu items, in order (shown by window.alt_actions_popup, list_actions.js). Each shows
	// only when it applies to the row and the user may do it.
	const ALT_ROW_ITEMS = [
		// View Details opens the employee's details page (Employee form)
		{ act: "view", label: __("View Details"), show: () => true },
		{ act: "suspend", label: __("Suspend User"), show: (r) => alt_is_hr() && !["Suspended", "Left"].includes(r.status) },
		{ act: "deactivate", label: __("Deactivate User"), show: (r) => alt_is_hr() && !["Inactive", "Left"].includes(r.status) },
		{ act: "activate", label: __("Activate User"), show: (r) => alt_is_hr() && ["Suspended", "Inactive"].includes(r.status) },
		{ act: "salary", label: __("Create Salary Structure"), show: () => frappe.model.can_create("Salary Structure Assignment") },
		{ act: "shift", label: __("Change Shift"), show: () => frappe.model.can_create("Shift Assignment") },
		{ act: "uniform", label: __("Issue Uniform"), show: (r) => r.status === "Active" && frappe.model.can_create("Employee Uniform Issue") },
	];

	function alt_row_action(act, name, listview) {
		const row = (listview.data || []).find((d) => d.name === name) || { name };
		if (act === "view") {
			frappe.set_route("Form", "Employee", name);
		} else if (act === "salary") {
			frappe.new_doc("Salary Structure Assignment", {
				employee: name,
				employee_name: row.employee_name,
				company: row.company,
			});
		} else if (act === "shift") {
			frappe.new_doc("Shift Assignment", {
				employee: name,
				employee_name: row.employee_name,
				company: row.company,
			});
		} else if (act === "uniform") {
			frappe.new_doc("Employee Uniform Issue", {
				employee: name,
				employee_name: row.employee_name,
				company: row.company,
			});
		} else if (act === "upload") {
			if (!frappe.model.can_create(DOC)) {
				frappe.msgprint(__("You are not permitted to upload documents."));
				return;
			}
			alt_upload_document(name);
		} else if (ALT_STATUS_ACTIONS[act]) {
			alt_change_status(act, row, listview);
		}
	}

	// Status actions (HR only; the Status field is read-only on the form): Suspend User -> Suspended,
	// Deactivate User -> Inactive, Activate User -> Active (setup/employee_exit.set_employee_status).
	// A Left employee (Exit) has none.
	const ALT_STATUS_ACTIONS = {
		suspend: { label: __("Suspend"), status: "Suspended" },
		deactivate: { label: __("Deactivate"), status: "Inactive" },
		activate: { label: __("Activate"), status: "Active" },
	};

	function alt_is_hr() {
		return ["HR Manager", "HR User", "System Manager"].some((r) => frappe.user.has_role(r));
	}

	function alt_change_status(act, row, listview) {
		const action = ALT_STATUS_ACTIONS[act];
		const who = frappe.utils.escape_html(row.employee_name || row.name);
		frappe.confirm(
			__("{0} {1}? The status becomes {2}.", [action.label, who.bold(), __(action.status)]) +
			(action.status !== "Active" ? "<br>" + __("Their user account is disabled.") : ""),
			() =>
				frappe
					.call({
						method: "alantech_erp.setup.employee_exit.set_employee_status",
						args: { employee: row.name, action: act },
						freeze: true,
					})
					.then(({ message }) => {
						frappe.show_alert({ message: __("{0}: {1}", [who, __(message)]), indicator: "green" });
						listview.refresh();
					})
		);
	}

	// Department filter must always include sub-departments ("All Departments" = everyone).
	// Frappe switches it to an exact "=" match for good once a department filter comes from the
	// URL or the saved list settings, after which a parent department finds nobody.
	function keep_department_tree_filter(listview) {
		const field = listview.page.fields_dict.department;
		if (!field || !field.df.condition) return;
		Object.defineProperty(field.df, "match_type", {
			get: () => field.df.condition,
			set: () => { },
			configurable: true,
		});
		if (field.get_value()) listview.refresh();
	}

	// Ask for employee + document type, then open a pre-filled Document form
	function alt_upload_document(employee) {
		const dialog = new frappe.ui.Dialog({
			title: __("Upload Document"),
			fields: [
				{
					fieldname: "employee",
					fieldtype: "Link",
					label: __("Employee"),
					options: "Employee",
					reqd: 1,
					default: employee || undefined,
					get_query: () => ({ filters: { status: "Active" } }),
					onchange: () => show_name(),
				},
				{
					fieldname: "employee_name",
					fieldtype: "Data",
					label: __("Employee Name"),
					read_only: 1,
				},
				{
					fieldname: "document_type",
					fieldtype: "Link",
					label: __("Document Type"),
					options: "Document Type Master",
					reqd: 1,
					get_query: () => ({ filters: { disabled: 0 } }),
				},
			],
			primary_action_label: __("Continue"),
			primary_action(values) {
				dialog.hide();
				frappe.new_doc(DOC, {
					reference_doctype: "Employee",
					reference_name: values.employee,
					document_type: values.document_type,
				});
			},
		});

		function show_name() {
			const emp = dialog.get_value("employee");
			if (!emp) return dialog.set_value("employee_name", "");
			frappe.db.get_value("Employee", emp, "employee_name").then((r) => {
				dialog.set_value("employee_name", (r.message && r.message.employee_name) || "");
			});
		}

		dialog.show();
		show_name();
	}
})();


// Row menu: close it on any other click, on scroll and when leaving the page
(function () {
	$(document).on("click.alt_emp_menu", () => $(".alt-emp-menu").remove());
	window.addEventListener("scroll", () => $(".alt-emp-menu").remove(), true);
	frappe.router?.on?.("change", () => $(".alt-emp-menu").remove());
})();

// Employee list layout: ID and Emp Number first, Reports To, Uniform Status & Kit, status count cards
// and the Uniform Ledger View menu. The uniform values are Employee fields kept in step by
// setup/employee_uniform_status.py, so the Uniform filter and sorting work like any other field.
(function alt_employee_list_layout() {
	const DT = "Employee";
	const UNI = "Employee Uniform Issue";
	const STATUS_API = "alantech_erp.setup.employee_uniform_status.employee_status_counts";
	const settings = (frappe.listview_settings[DT] = frappe.listview_settings[DT] || {});
	const COLUMNS = [
		["employee_number", __("Emp Number")],
		["employee_name", __("Full Name")],
		["status_indicator"],
		["department", __("Department")],
		["designation", __("Designation")],
		["grade", __("Grade")],
		["employment_type", __("Emp Type")],
		["branch", __("Branch")],
		["default_shift", __("Shift")],
		["reports_to", __("Reports To")],
		["alt_uniform_status", __("Uniform Status & Kit"), 240],
	];
	const UNI_FIELDS = ["alt_uniform_status", "alt_uniform_issue", "alt_uniform_qty", "alt_uniform_size",
		"alt_uniform_kit", "alt_uniform_due_date"];
	settings.add_fields = Array.from(new Set([...(settings.add_fields || []), "employee_number", "reports_to",
		"branch", "grade", "default_shift", "department", "designation", ...UNI_FIELDS]));

	// Columns: the first (Subject) column is the ID, with the row checkbox; then the list above
	const ListView = frappe.views && frappe.views.ListView;
	if (ListView && !ListView.prototype.__alt_employee_columns) {
		const setup_columns = ListView.prototype.setup_columns;
		ListView.prototype.setup_columns = async function (...args) {
			await setup_columns.apply(this, args);
			if (this.doctype !== DT) return;
			const columns = [{ type: "Subject", df: { label: __("ID"), fieldname: "name", width: 140 } }, { type: "Tag" }];
			for (const [fieldname, label, width] of COLUMNS) {
				if (fieldname === "status_indicator") {
					columns.push({ type: "Status" });
					continue;
				}
				const df = frappe.meta.get_docfield(DT, fieldname);
				if (!df) continue;
				columns.push({ type: "Field", df: { ...df, label, ...(width ? { width } : {}) } });
			}
			this.columns = columns;
			await this.ensure_column_fields_fetched();
		};
		ListView.prototype.__alt_employee_columns = true;
	}

	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const pcs = (q) => (flt(q) === cint(q) ? cint(q) : flt(q));

	settings.formatters = settings.formatters || {};
	settings.formatters.alt_uniform_status = (value, df, doc) => {
		const status = doc.alt_uniform_status || "Not Issued";
		const size = doc.alt_uniform_size ? ` (${__("Size {0}", [esc(doc.alt_uniform_size)])})` : "";
		if (status === "Issued") {
			return `<div class="alt-uni-chip alt-uni-issued" data-alt-uni="open" data-issue="${esc(doc.alt_uniform_issue)}"
				title="${esc(doc.alt_uniform_kit)}">
				<div class="alt-uni-line"><span class="alt-uni-dot"></span>${__("Issued")} · ${pcs(doc.alt_uniform_qty)} ${__("pcs")}${size} ›</div>
				<div class="alt-uni-sub">${esc(doc.alt_uniform_kit)}</div></div>`;
		}
		if (status === "Due for Reissue") {
			return `<div class="alt-uni-chip alt-uni-due" data-alt-uni="issue" title="${__("Click to Reissue")}">
				<div class="alt-uni-line"><span class="alt-uni-dot"></span>${__("Due for Reissue")}${doc.alt_uniform_size ? " · " + __("Size {0}", [esc(doc.alt_uniform_size)]) : ""} ↻</div>
				<div class="alt-uni-sub">${__("Due")}: ${frappe.datetime.str_to_user(doc.alt_uniform_due_date)} • ${__("Click to Reissue")}</div></div>`;
		}
		const add = frappe.model.can_create(UNI) && doc.status === "Active"
			? `<a class="alt-uni-add" data-alt-uni="issue">+ ${__("Issue")}</a>` : "";
		return `<div class="alt-uni-none-wrap"><span class="alt-uni-chip alt-uni-none"><span class="alt-uni-dot"></span>${__("Not Issued")}</span>${add}</div>`;
	};
	// Reports To: the manager's name (filled in after render, see fill_reports_to)
	settings.formatters.reports_to = (value) =>
		value ? `<span class="alt-rt ellipsis" data-emp="${esc(value)}" title="${esc(value)}">${esc(names[value] || value)}</span>` : "";
	const names = {};

	const prev_onload = settings.onload;
	settings.onload = function (listview) {
		if (prev_onload) prev_onload.apply(this, arguments);
		add_style();
		add_cards(listview);
		add_ledger_menu(listview);
		bind_uniform_clicks(listview);
	};
	const prev_refresh = settings.refresh;
	settings.refresh = function (listview) {
		if (prev_refresh) prev_refresh.apply(this, arguments);
		update_cards(listview);
		fill_reports_to(listview);
	};

	function add_ledger_menu(listview) {
		if (!frappe.model.can_read(UNI)) return;
		const group = __("Uniform Ledger View");
		listview.page.add_inner_button(__("Uniform Issue Register"), () =>
			frappe.set_route("query-report", "Employee Uniform Issue Register"), group);
		listview.page.add_inner_button(__("Uniform Issues"), () => frappe.set_route("List", UNI), group);
		if (frappe.model.can_read("Uniform Deduction")) {
			listview.page.add_inner_button(__("Uniform Deductions"), () => frappe.set_route("List", "Uniform Deduction"), group);
		}
	}

	// the chip opens the latest issue; "+ Issue" and a due chip start a new issue. A capture listener
	// runs before the list's own row click, which would open the employee.
	function bind_uniform_clicks(listview) {
		if (listview.__alt_uni_bound) return;
		listview.__alt_uni_bound = true;
		listview.$result[0].addEventListener("click", (ev) => {
			const el = ev.target.closest("[data-alt-uni]");
			if (!el) return;
			ev.preventDefault();
			ev.stopPropagation();
			const row = ev.target.closest(".list-row");
			const name = row && $(row).find(".list-row-checkbox").attr("data-name");
			const doc = (listview.data || []).find((d) => d.name === name);
			if (el.dataset.altUni === "open" && el.dataset.issue) {
				frappe.set_route("Form", UNI, el.dataset.issue);
			} else if (doc && frappe.model.can_create(UNI)) {
				frappe.new_doc(UNI, { employee: doc.name });
			}
		}, true);
	}

	function fill_reports_to(listview) {
		const ids = [...new Set((listview.data || []).map((d) => d.reports_to).filter((v) => v && !names[v]))];
		const paint = () => listview.$result.find(".alt-rt").each(function () {
			const id = this.dataset.emp;
			if (names[id]) $(this).text(names[id]);
		});
		if (!ids.length) return paint();
		frappe.db.get_list(DT, { filters: { name: ["in", ids] }, fields: ["name", "employee_name"], limit: ids.length })
			.then((rows) => {
				rows.forEach((r) => (names[r.name] = r.employee_name || r.name));
				paint();
			});
	}

	// Status cards: counts under the list's filters (its Status filter aside); a click filters by status
	const CARDS = [
		{ key: "total", label: __("Total Employees"), tone: "neutral", icon: "users" },
		{ key: "Suspended", label: __("Suspended Employees"), sub: __("Access & payroll paused"), tone: "orange", icon: "pause" },
		{ key: "Left", label: __("Left Employees"), sub: __("Exited / separated"), tone: "red", icon: "x" },
		{ key: "Inactive", label: __("Inactive Employees"), sub: __("Account deactivated"), tone: "blue", icon: "gear" },
		{ key: "Active", label: __("Active Employees"), sub: __("Currently working"), tone: "green", icon: "check" },
	];
	const ICON_MARK = {
		users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
		pause: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="M17 15v6M21 15v6"/>',
		x: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="m17 15 5 5M22 15l-5 5"/>',
		gear: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h4"/><circle cx="18" cy="18" r="3"/>',
		check: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="m16 18 2 2 4-4"/>',
	};
	const icon = (k) => `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"
		stroke-linecap="round" stroke-linejoin="round">${ICON_MARK[k]}</svg>`;

	function add_cards(listview) {
		if (listview.$alt_cards) return;
		listview.$alt_cards = $(`<div class="alt-emp-cards">${CARDS.map((c) => `
			<button type="button" class="alt-emp-card alt-tone-${c.tone}" data-key="${c.key}">
				<div class="alt-emp-card-text">
					<div class="alt-emp-card-label">${c.label}</div>
					<div class="alt-emp-card-count">–</div>
					<div class="alt-emp-card-sub">${c.sub || ""}</div>
				</div>
				<span class="alt-emp-card-icon">${icon(c.icon)}</span>
			</button>`).join("")}</div>`);
		const $anchor = listview.page.page_form;
		if ($anchor && $anchor.length) listview.$alt_cards.insertBefore($anchor);
		else listview.$alt_cards.prependTo(listview.$frappe_list);
		listview.$alt_cards.on("click", ".alt-emp-card", function () {
			const key = this.dataset.key;
			listview.filter_area.remove("status").then(() => {
				if (key !== "total") listview.filter_area.add(DT, "status", "=", key);
			});
		});
	}

	function update_cards(listview) {
		if (!listview.$alt_cards) return;
		const filters = listview.get_filters_for_args();
		const status = (filters.find((f) => f[1] === "status" && f[2] === "=") || [])[3] || "total";
		const branch = (filters.find((f) => f[1] === "branch" && f[2] === "=") || [])[3];
		listview.$alt_cards.find(".alt-emp-card").each(function () {
			$(this).toggleClass("is-selected", this.dataset.key === status);
		});
		listview.$alt_cards.find('[data-key="total"] .alt-emp-card-sub')
			.text(branch ? __("{0} Branch", [branch]) : __("All branches"));
		frappe.xcall(STATUS_API, { filters }).then((counts) => {
			Object.entries(counts || {}).forEach(([key, n]) => {
				listview.$alt_cards.find(`[data-key="${key}"] .alt-emp-card-count`).text(n);
			});
		});
	}

	function add_style() {
		if (document.getElementById("alt-emp-list-style")) return;
		$(`<style id="alt-emp-list-style">
			.alt-emp-cards{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:0 0 12px}
			@media (max-width:991px){.alt-emp-cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
			.alt-emp-card{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;text-align:left;
				padding:14px 16px;border:1px solid var(--border-color);border-radius:12px;background:var(--card-bg, var(--fg-color));cursor:pointer}
			.alt-emp-card:hover{border-color:var(--gray-400)}
			.alt-emp-card.is-selected{border:2px solid var(--text-color);padding:13px 15px}
			.alt-emp-card-label{font-size:12px;color:var(--text-muted)}
			.alt-emp-card-count{font-size:22px;font-weight:700;color:var(--heading-color, var(--text-color));line-height:1.3}
			.alt-emp-card-sub{font-size:11px;color:var(--text-light);min-height:14px}
			.alt-emp-card-icon{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:10px;flex:none}
			.alt-tone-neutral .alt-emp-card-icon{background:var(--gray-100);color:var(--gray-700)}
			.alt-tone-orange .alt-emp-card-icon{background:var(--orange-50, #fff7ed);color:var(--orange-500, #f97316)}
			.alt-tone-red .alt-emp-card-icon{background:var(--red-50, #fef2f2);color:var(--red-500, #ef4444)}
			.alt-tone-blue .alt-emp-card-icon{background:var(--blue-50, #eff6ff);color:var(--blue-500, #3b82f6)}
			.alt-tone-green .alt-emp-card-icon{background:var(--green-50, #f0fdf4);color:var(--green-600, #16a34a)}
			.alt-uni-chip{display:inline-block;max-width:100%;padding:3px 9px;border-radius:8px;border:1px solid;font-size:11px;
				line-height:1.35;cursor:pointer;overflow:hidden;vertical-align:middle}
			.alt-uni-line{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
			.alt-uni-sub{font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
			.alt-uni-dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:currentColor;margin-right:5px;vertical-align:middle}
			.alt-uni-issued{color:var(--green-700, #15803d);background:var(--green-50, #f0fdf4);border-color:var(--green-200, #bbf7d0)}
			.alt-uni-due{color:var(--red-600, #dc2626);background:var(--red-50, #fef2f2);border-color:var(--red-200, #fecaca)}
			.alt-uni-none{color:var(--text-muted);background:var(--gray-50, #f9fafb);border-color:var(--border-color);font-weight:600;cursor:default}
			.alt-uni-none-wrap{display:flex;align-items:center;gap:6px}
			.alt-uni-add{font-size:10px;text-decoration:underline;color:var(--text-muted)}
			.frappe-list .list-row-col[data-fieldname="alt_uniform_status"]{overflow:visible}
		</style>`).appendTo(document.head);
	}
})();
