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

		// in the Bulk Actions menu of the list header (see alt_employee_list_layout below); Report View
		// has no Bulk Actions menu
		if (listview.view_name !== "Report") {
			listview.page.add_inner_button(__("Upload Document"), () => {
				const selected = listview.get_checked_items(true);
				alt_upload_document(selected.length === 1 ? selected[0] : null);
			}, __("Bulk Actions"));
		}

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
		// Actions is always the last column, whichever columns are shown (Columns ▾): an existing
		// header cell / row cell is moved back to the end of its row on every refresh
		const $head = listview.$result.find(".list-row-head .level-left:not(.checkbox-actions)").first();
		if ($head.length && !$head.find(".alt-emp-actions-head").length) {
			$head.append(`<div class="list-row-col alt-emp-actions-head">${__("Actions")}</div>`);
		}
		const head_cell = $head.children(".alt-emp-actions-head")[0];
		if (head_cell && head_cell !== $head[0].lastElementChild) $head[0].appendChild(head_cell);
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
			const $own = $row.find(".alt-emp-actions");
			if ($own.length) {
				const left = $own[0].parentElement;
				if (left && $own[0] !== left.lastElementChild) left.appendChild($own[0]);
				return;
			}
			const name = $row.find(".list-row-checkbox").data("name");
			if (!name) return;

			const $cell = $(`
				<div class="list-row-col alt-emp-actions">
					<button type="button" class="btn btn-xs btn-default alt-emp-dots"
						aria-label="${__("Actions")}"><svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg></button>
				</div>`);

			// same menu design as the page "..." menu (window.alt_row_menu, list_actions.js);
			// the items are worked out on every open, so they follow the row's current status
			window.alt_row_menu($cell.find(".alt-emp-dots"), () => alt_row_menu_items(name, listview));

			// keep the row click (open form) from firing on the cell
			$cell.on("click", (e) => e.stopPropagation());
			$row.find(".level-left").first().append($cell);
		});

		alt_set_actions_width(listview, alt_actions_width);
	}

	// Row menu items, in order (shown by window.alt_row_menu, list_actions.js), in sections
	// headed by `group`. Each shows only when it applies to the row and the user may do it.
	const G_EMP = __("Employee"), G_STATUS = __("Account Status"), G_HR = __("HR Actions");
	const ALT_ROW_ITEMS = [
		// View Details opens the employee's details page (Employee form)
		{ act: "view", group: G_EMP, label: __("View Details"), show: () => true },
		{ act: "suspend", group: G_STATUS, label: __("Suspend User"), show: (r) => alt_is_hr() && !["Suspended", "Left"].includes(r.status) },
		{ act: "deactivate", group: G_STATUS, label: __("Deactivate User"), show: (r) => alt_is_hr() && !["Inactive", "Left"].includes(r.status) },
		{ act: "activate", group: G_STATUS, label: __("Activate User"), show: (r) => alt_is_hr() && ["Suspended", "Inactive"].includes(r.status) },
		{ act: "salary", group: G_HR, label: __("Create Salary Structure"), show: () => frappe.model.can_create("Salary Structure Assignment") },
		{ act: "shift", group: G_HR, label: __("Change Shift"), show: () => frappe.model.can_create("Shift Assignment") },
		// within the reissue timeframe of the last yearly issue (Uniform Issue Settings > Reissue Deduction
		// Days) a damaged / lost uniform goes through a reissue request; after it, a new yearly issue
		// (ClickUp 14yr2e590xt)
		{ act: "uniform", group: G_HR, label: __("Issue Uniform"), show: (r) => r.status === "Active" && !alt_in_reissue_window(r) && frappe.model.can_create("Employee Uniform Issue") },
		{ act: "reissue", group: G_HR, label: __("Request Uniform Reissue"), show: (r) => r.status === "Active" && alt_in_reissue_window(r) && frappe.model.can_create("Uniform Reissue Request") },
	];

	// Reissue Deduction Days of Uniform Issue Settings, loaded once per page (0 = no window)
	let alt_reissue_days = null;
	frappe.call({
		method: "alantech_erp.alantech.doctype.uniform_issue_settings.uniform_issue_settings.get_uniform_defaults",
	}).then(({ message }) => { alt_reissue_days = (message && message.reissue_deduction_days) || 0; });

	// issued a yearly uniform less than Reissue Deduction Days ago
	function alt_in_reissue_window(row) {
		if (!row.alt_uniform_issue_date || !alt_reissue_days) return false;
		return frappe.datetime.get_day_diff(frappe.datetime.get_today(), row.alt_uniform_issue_date) < alt_reissue_days;
	}

	// the items of one row's menu, worked out on every open so they follow the row's current status.
	// Suspended, Inactive and Left employees get View Details plus, for HR, the Account Status items
	// that apply (none for Left, see their `show`); no HR Actions.
	function alt_row_menu_items(name, listview) {
		const row = (listview.data || []).find((d) => d.name === name) || { name };
		const items = ALT_ROW_ITEMS.filter((item) => item.show(row) &&
			(!row.status || row.status === "Active" || item.act === "view" || item.group === G_STATUS));
		return items.map((item) => ({
			label: item.label,
			group: item.group,
			action: () => alt_row_action(item.act, name, listview),
		}));
	}

	function alt_row_action(act, name, listview) {
		const row = (listview.data || []).find((d) => d.name === name) || { name };
		if (act === "view") {
			frappe.set_route("Form", "Employee", name);
		} else if (act === "salary") {
			// ClickUp 14yr2e5964a: the same as the form's Create Salary Structure button, payroll
			// fields checked first: the form opens and runs it (employee.js alt_salary_button)
			frappe.alt_salary_intent = name;
			frappe.set_route("Form", "Employee", name);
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
		} else if (act === "reissue") {
			frappe.new_doc("Uniform Reissue Request", {
				employee: name,
				employee_name: row.employee_name,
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

// Employee list layout (design: header actions, KPI cards, one toolbar, consolidated columns).
//   Header      Views ▾ (List / Report / ...) | Export (Report View only) |
//               Bulk Actions ▾ (Upload Document, uniform registers) | + Add Employee.
//               The AlanTech toolbar (alantech_branding pageConfig.js "employee") adopts these
//               buttons and adds the view switcher; no refresh icon for this list.
//   KPI cards   Total, Active, Suspended, Inactive, Left: counts under the list's other filters;
//               a click filters by that status; the selected card wears its own colour.
//   Toolbar     one search box (alantech_branding listSearch.js, fields below), Department / Branch /
//               Status pills, Advanced Filter (Frappe's Filter popup, with its count), Columns ▾,
//               List / Grid (Image view).
//   Columns     Employee (avatar, name, "ID (Emp Number)") | Designation & Department |
//               Grade & Type | Branch & Shift | Reporting To | Phone & Email | Status | Created On | Actions (always last, pinned
//               right). Uniform Status & Kit is off until switched on in Columns ▾. Empty values show a muted "—".
//   Footer      numbered pages + "10 per page" (alantech_branding nativePager.js, alt_pager below).
//   Report View the same header (view switcher, Export) without Bulk Actions or Add Employee, no KPI
//               cards, no List / Grid; its datatable keeps Frappe's own cell values. Default columns:
//               ID, Full Name, Image, Department, Employment Type, Designation, Branch, Status, Created On
//               (REPORT_DEFAULT_FIELDS), stretched to the card's width (fit_report_columns). Columns ▾
//               there lists the report table's columns (open_report_columns).
// The uniform values are Employee fields kept in step by setup/employee_uniform_status.py.
(function alt_employee_list_layout() {
	const DT = "Employee";
	const UNI = "Employee Uniform Issue";
	const STATUS_API = "alantech_erp.setup.employee_uniform_status.employee_status_counts";
	const PREFS_KEY = "alt_employee_list_columns";
	const settings = (frappe.listview_settings[DT] = frappe.listview_settings[DT] || {});

	// columns after the Employee column; `off` = hidden until switched on in Columns ▾
	const COLUMNS = [
		{ key: "designation", label: __("Designation & Department"), width: 210 },
		{ key: "grade", label: __("Grade & Type"), width: 140 },
		{ key: "branch", label: __("Branch & Shift"), width: 160 },
		{ key: "reports_to", label: __("Reporting To"), width: 160 },
		{ key: "cell_number", label: __("Phone & Email"), width: 200 },
		{ key: "status", label: __("Status"), fixed: true },
		// off by default (switch it on in Columns ▾); a choice saved there wins over `off`
		{ key: "alt_uniform_status", label: __("Uniform Status & Kit"), width: 240, off: true },
		{ key: "creation", label: __("Created On"), width: 120 },
	];
	const UNI_FIELDS = ["alt_uniform_status", "alt_uniform_issue", "alt_uniform_issue_date", "alt_uniform_qty", "alt_uniform_size",
		"alt_uniform_kit", "alt_uniform_due_date"];
	settings.add_fields = Array.from(new Set([...(settings.add_fields || []), "employee_name", "employee_number",
		"reports_to", "branch", "grade", "employment_type", "default_shift", "department", "designation", "image",
		"cell_number", "company_email", "personal_email", ...UNI_FIELDS]));
	// alantech_branding listSearch.js / nativePager.js read these
	settings.alt_search_fields = ["employee_name", "employee_number", "department", "designation", "branch",
		"grade", "employment_type", "default_shift", "cell_number", "company_email", "personal_email"];
	settings.alt_search_placeholder = __("Search by name, ID, department...");
	settings.alt_pager = { pages: true, sizes: [10, 20, 50, 100], size: 10 };
	settings.alt_fit_columns = true; // no sideways scroll on a desktop screen (listGrid.js)
	settings.alt_fit_reserve = 90; // the Actions column, added after render (alt_add_actions_column)
	// cards and toolbar are this file's own: the shared list design (alantech_branding listDesign.js)
	// only adds the Created On column formatter
	settings.alt_own_list_layout = true;
	// Created On is one of COLUMNS here (shown or hidden from Columns ▾): listDesign.js must not
	// add a second one, which would stay in the table after it is switched off
	settings.alt_created_column = false;

	const prefs = () => {
		try {
			return JSON.parse(localStorage.getItem(PREFS_KEY) || "{}") || {};
		} catch (e) {
			return {};
		}
	};
	const shown = (col) => col.fixed || (prefs()[col.key] ?? !col.off);

	// Each page load starts with Uniform Status & Kit unticked and Created On ticked, whatever
	// was chosen last time; a choice in Columns ▾ holds until the page is reloaded.
	// The other columns keep their saved choice.
	try {
		const p = prefs();
		p.alt_uniform_status = false;
		p.creation = true;
		localStorage.setItem(PREFS_KEY, JSON.stringify(p));
	} catch (e) {
		/* storage unavailable: COLUMNS' defaults apply */
	}

	// Columns: Employee (the Subject column, on the name) and the visible ones above
	const ListView = frappe.views && frappe.views.ListView;
	if (ListView && !ListView.prototype.__alt_employee_columns) {
		const setup_columns = ListView.prototype.setup_columns;
		ListView.prototype.setup_columns = async function (...args) {
			await setup_columns.apply(this, args);
			if (this.doctype !== DT) return;
			const columns = [{ type: "Subject", df: { label: __("Employee"), fieldname: "employee_name", width: 270 } }];
			for (const col of COLUMNS.filter(shown)) {
				if (col.key === "status") {
					columns.push({ type: "Status" });
					continue;
				}
				if (col.key === "creation") {
					// formatted by alantech_branding listDesign.js (date, full time in the tooltip)
					columns.push({ type: "Field", df: { label: col.label, fieldname: "creation", fieldtype: "Datetime", width: col.width } });
					continue;
				}
				const df = frappe.meta.get_docfield(DT, col.key);
				if (df) columns.push({ type: "Field", df: { ...df, label: col.label, width: col.width } });
			}
			this.columns = columns;
			await this.ensure_column_fields_fetched();
		};

		// Employee cell: initials avatar (coloured by name) and "HR-EMP-00127 (E164)" under the name.
		// alantech_branding listGrid.js builds the avatar + ID first; this only adjusts them.
		const get_subject_element = ListView.prototype.get_subject_element;
		ListView.prototype.get_subject_element = function (doc) {
			const div = get_subject_element.apply(this, arguments);
			if (this.doctype !== DT) return div;
			try {
				const avatar = div.querySelector(".at-subj__avatar");
				if (avatar && !avatar.querySelector("img")) {
					avatar.textContent = initials(doc.employee_name || doc.name);
					avatar.classList.add(`alt-av-${tone(doc.employee_name || doc.name)}`);
				}
				const id = div.querySelector(".at-subj__id");
				if (id && doc.employee_number && doc.employee_number !== doc.name) {
					id.textContent = `${doc.name} (${doc.employee_number})`;
				}
			} catch (e) {
				/* keep the cell as drawn */
			}
			return div;
		};
		// Each time the list view opens: the Active card selected and newest first (Created On),
		// whatever filter / sort was saved last. The other saved filters (department, branch, ...)
		// stay; a link that opens the list with its own filters (route options) still wins.
		const setup_defaults = ListView.prototype.setup_defaults;
		ListView.prototype.setup_defaults = function (...args) {
			const ret = setup_defaults.apply(this, args);
			if (this.doctype !== DT || (this.view_name && this.view_name !== "List")) return ret;
			return Promise.resolve(ret).then((value) => {
				this.filters = [
					...(this.filters || []).filter((f) => f[1] !== "status"),
					[DT, "status", "=", "Active"],
				];
				this.sort_by = "creation";
				this.sort_order = "desc";
				return value;
			});
		};
		ListView.prototype.__alt_employee_columns = true;
	}

	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const pcs = (q) => (flt(q) === cint(q) ? cint(q) : flt(q));
	const DASH = '<span class="alt-dash">—</span>';
	function initials(name) {
		const words = String(name || "").replace(/[^\p{L}\p{N} ]/gu, " ").trim().split(/\s+/).filter(Boolean);
		if (!words.length) return "?";
		return ((words[0][0] || "") + (words.length > 1 ? words[words.length - 1][0] : words[0][1] || "")).toUpperCase();
	}
	function tone(name) {
		let h = 0;
		for (const ch of String(name || "")) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
		return h % 6;
	}
	// bold first line, muted second line; "—" for a missing first line
	const two = (main, sub) =>
		`<div class="alt-two"><div class="alt-two__main ellipsis" title="${esc(main)}">${main ? esc(main) : DASH}</div>` +
		(sub ? `<div class="alt-two__sub ellipsis" title="${esc(sub)}">${esc(sub)}</div>` : "") +
		"</div>";

	settings.formatters = settings.formatters || {};
	settings.formatters.designation = (value, df, doc) =>
		!doc.designation && !doc.department ? DASH : two(doc.designation, doc.department);
	settings.formatters.branch = (value, df, doc) =>
		!doc.branch && !doc.default_shift ? DASH : two(doc.branch, doc.default_shift);
	// Phone & Email: mobile number, then the company email (else the personal one)
	settings.formatters.cell_number = (value, df, doc) => {
		const email = doc.company_email || doc.personal_email;
		return !doc.cell_number && !email ? DASH : two(doc.cell_number, email);
	};
	settings.formatters.grade = (value, df, doc) =>
		!doc.grade && !doc.employment_type ? DASH : two(doc.grade, doc.employment_type);
	// Reporting To: drawn like the Employee cell — initials avatar, the manager's name as a link to
	// their Employee form (Details tab), and "HR-EMP-00127 (E164)" under it (filled in after render, see fill_reports_to)
	const people = {}; // employee ID -> { name, number }
	const emp_id_label = (id) => {
		const number = people[id] && people[id].number;
		return number && number !== id ? `${id} (${number})` : id;
	};
	const details_href = (id) => frappe.utils.get_form_link(DT, id);
	settings.formatters.reports_to = (value) => {
		if (!value) return DASH;
		const name = (people[value] && people[value].name) || value;
		return `<span class="alt-rt" data-emp="${esc(value)}">
			<span class="alt-rt__av alt-av-${tone(name)}" aria-hidden="true">${esc(initials(name))}</span>
			<span class="alt-rt__text">
				<a class="alt-rt__name ellipsis" href="${esc(details_href(value))}" data-alt-rt-open="${esc(value)}"
					title="${esc(__("Open {0}", [name]))}">${esc(name)}</a>
				<span class="alt-rt__id ellipsis">${esc(emp_id_label(value))}</span>
			</span></span>`;
	};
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

	const prev_onload = settings.onload;
	settings.onload = function (listview) {
		add_style();
		// header buttons: Export (Report View only), then the Bulk Actions group (the Upload Document
		// block above, via prev_onload, and add_bulk_actions)
		add_header_actions(listview);
		if (prev_onload) prev_onload.apply(this, arguments);
		// Report View: the table and its toolbar only (no Bulk Actions, Add Employee, KPI cards,
		// Columns / List / Grid tools)
		if (listview.view_name === "Report") {
			hide_add_button(listview);
		} else {
			add_bulk_actions(listview);
			add_cards(listview);
		}
		bind_uniform_clicks(listview);
		bind_reports_to_clicks(listview);
	};
	const prev_refresh = settings.refresh;
	settings.refresh = function (listview) {
		if (prev_refresh) prev_refresh.apply(this, arguments);
		update_cards(listview);
		fill_reports_to(listview);
		add_toolbar(listview);
		schedule_fit(listview);
	};

	// ------------------------------------------------------------------ header actions
	function add_header_actions(listview) {
		// Export only in Report View: the list (and grid) view gets no Export button, and Frappe's
		// own "Export" in the Actions menu for selected rows is taken out there too
		if (listview.view_name !== "Report") {
			const label = encodeURIComponent(__("Export", null, "Button in list view actions menu"));
			listview.page.actions.find(`.menu-item-label[data-label="${label}"]`).closest("li").remove();
		} else if (frappe.model.can_export(DT)) {
			listview.page.add_inner_button(__("Export"), () => {
				const filters = listview.get_filters_for_args();
				frappe.require("data_import_tools.bundle.js", () => {
					const exporter = new frappe.data_import.DataExporter(DT, "Insert New Records", "CSV", true);
					if (filters.length) {
						exporter.dialog.set_value("export_records", "by_filter");
						exporter.filter_group.add_filters_to_filter_group(filters);
					}
				});
			});
		}
	}

	// Frappe draws "Add Employee" before onload and again whenever the row selection is cleared
	// (toggle_actions_menu_button): this view never draws it
	function hide_add_button(listview) {
		listview.set_primary_action = function () {
			this.page.clear_primary_action();
		};
		listview.page.clear_primary_action();
	}

	function add_bulk_actions(listview) {
		const group = __("Bulk Actions");
		if (frappe.model.can_read(UNI)) {
			listview.page.add_inner_button(__("Uniform Issue Register"), () =>
				frappe.set_route("query-report", "Employee Uniform Issue Register"), group);
			listview.page.add_inner_button(__("Uniform Issues"), () => frappe.set_route("List", UNI), group);
			if (frappe.model.can_read("Uniform Reissue Request")) {
				listview.page.add_inner_button(__("Uniform Reissue Requests"),
					() => frappe.set_route("List", "Uniform Reissue Request"), group);
			}
			if (frappe.model.can_read("Uniform Deduction")) {
				listview.page.add_inner_button(__("Uniform Deductions"), () => frappe.set_route("List", "Uniform Deduction"), group);
			}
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

	// the manager's name opens their Employee form on the Details (first) tab. A capture listener runs
	// before the list's own row click, which would open the row's employee instead.
	function bind_reports_to_clicks(listview) {
		if (listview.__alt_rt_bound) return;
		listview.__alt_rt_bound = true;
		listview.$result[0].addEventListener("click", (ev) => {
			const el = ev.target.closest("[data-alt-rt-open]");
			if (!el) return;
			ev.stopPropagation();
			if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button !== 0) return; // new tab: the browser follows the href
			ev.preventDefault();
			open_details(el.dataset.altRtOpen);
		}, true);
	}

	function open_details(id) {
		frappe.set_route("Form", DT, id);
		// a form opened before comes back on its last tab, so pick the first (Details) tab once it is shown
		let tries = 0;
		const timer = setInterval(() => {
			const frm = window.cur_frm;
			const ready = frm && frm.doctype === DT && frm.docname === id && frm.layout && (frm.layout.tabs || []).length;
			if (ready) {
				clearInterval(timer);
				const tab = frm.layout.tabs.find((t) => !t.is_hidden());
				if (tab && !tab.is_active()) tab.set_active();
			} else if (++tries > 50) {
				clearInterval(timer);
			}
		}, 100);
	}

	function fill_reports_to(listview) {
		const ids = [...new Set((listview.data || []).map((d) => d.reports_to).filter((v) => v && !people[v]))];
		const paint = () => listview.$result.find(".alt-rt").each(function () {
			const id = this.dataset.emp;
			const person = people[id];
			if (!person) return;
			$(this).find(".alt-rt__name").text(person.name)
				.attr("title", __("Open {0}", [person.name]));
			$(this).find(".alt-rt__id").text(emp_id_label(id));
			$(this).find(".alt-rt__av").text(initials(person.name))
				.attr("class", `alt-rt__av alt-av-${tone(person.name)}`);
		});
		if (!ids.length) return paint();
		frappe.db.get_list(DT, {
			filters: { name: ["in", ids] }, fields: ["name", "employee_name", "employee_number"], limit: ids.length,
		}).then((rows) => {
			rows.forEach((r) => (people[r.name] = { name: r.employee_name || r.name, number: r.employee_number }));
			paint();
		});
	}

	// ------------------------------------------------------------------ KPI cards
	// in order of importance; the selected card (the list's Status filter) wears its colour
	const CARDS = [
		{ key: "total", label: __("Total Employees"), tone: "neutral", icon: "users" },
		{ key: "Active", label: __("Active Employees"), sub: __("Currently working"), tone: "green", icon: "check" },
		{ key: "Suspended", label: __("Suspended Employees"), sub: __("Access & payroll paused"), tone: "amber", icon: "pause" },
		{ key: "Inactive", label: __("Inactive Employees"), sub: __("Account deactivated"), tone: "blue", icon: "gear" },
		{ key: "Left", label: __("Left Employees"), sub: __("Exited / separated"), tone: "rose", icon: "x" },
	];
	const ICON_MARK = {
		users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
		pause: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="M17 15v6M21 15v6"/>',
		x: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="m17 15 5 5M22 15l-5 5"/>',
		gear: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h4"/><circle cx="18" cy="18" r="3"/>',
		check: '<circle cx="10" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h5"/><path d="m16 18 2 2 4-4"/>',
		list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
		grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
		columns: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
		chevron: '<path d="m6 9 6 6 6-6"/>',
		search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
	};
	const icon = (k, size = 18) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor"
		stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON_MARK[k]}</svg>`;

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
			set_filter(listview, "status", this.dataset.key === "total" ? "" : this.dataset.key);
		});
	}

	function update_cards(listview) {
		if (!listview.$alt_cards) return;
		const filters = listview.get_filters_for_args();
		const status = filter_value(listview, "status") || "total";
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

	// ------------------------------------------------------------------ filters
	// The list's value for a field (any condition: Department uses "descendants of (inclusive)")
	function filter_value(listview, field) {
		const f = listview.get_filters_for_args().find((x) => x[1] === field);
		return f ? f[3] : "";
	}
	// Through the standard filter box when the field has one (Frappe's own path, keeps the
	// Department tree condition), else as a filter
	function set_filter(listview, field, value) {
		const box = listview.page.fields_dict[field];
		if (box) return box.set_value(value || "");
		return listview.filter_area.remove(field).then(() => {
			if (value) listview.filter_area.add(DT, field, "=", value);
		});
	}

	const PILLS = [
		{ field: "department", label: __("Department"), doctype: "Department", search: true },
		{ field: "branch", label: __("Branch"), doctype: "Branch", search: true },
		{ field: "status", label: __("Status"), options: ["Active", "Suspended", "Inactive", "Left"] },
	];
	const pill_options = {};
	function load_options(pill) {
		if (pill.options) return Promise.resolve(pill.options);
		pill_options[pill.field] ||= frappe.db
			.get_list(pill.doctype, { fields: ["name"], limit: 0, order_by: "name asc" })
			.then((rows) => rows.map((r) => r.name));
		return pill_options[pill.field];
	}

	// ------------------------------------------------------------------ table toolbar
	function add_toolbar(listview) {
		const form = listview.page.page_form && listview.page.page_form[0];
		if (!form) return;
		// pills: right after the search box (alantech_branding listSearch.js), or first
		let $pills = $(form).children(".alt-emp-pills");
		if (!$pills.length) {
			$pills = $(`<div class="alt-emp-pills">${PILLS.map((p) => `
				<button type="button" class="alt-emp-pill" data-field="${p.field}">
					<span class="alt-emp-pill__text"></span>${icon("chevron", 14)}</button>`).join("")}</div>`);
			$pills.on("click", ".alt-emp-pill", function (e) {
				e.stopPropagation();
				const pill = PILLS.find((p) => p.field === this.dataset.field);
				open_pill(listview, pill, this);
			});
		}
		const search = form.querySelector(":scope > .at-list-search");
		if (search && search.nextElementSibling !== $pills[0]) search.after($pills[0]);
		else if (!search && form.firstElementChild !== $pills[0]) form.prepend($pills[0]);
		$pills.find(".alt-emp-pill").each(function () {
			const pill = PILLS.find((p) => p.field === this.dataset.field);
			const value = filter_value(listview, pill.field);
			$(this).toggleClass("is-set", !!value)
				.find(".alt-emp-pill__text").text(`${pill.label}: ${value ? __(value) : __("All")}`);
		});

		// Frappe's Filter button = the advanced filter popup; its count badge stays Frappe's
		const $label = listview.filter_area?.filter_button?.find(".es-button__label");
		if ($label && $label.length && $label.text() !== __("Advanced Filter")) $label.text(__("Advanced Filter"));

		// Columns ▾ and List / Grid, inside the filter section, after Advanced Filter (one row at any width).
		// Report View: Columns ▾ only, listing the report table's own columns (open_report_columns).
		const report = listview.view_name === "Report";
		const section = form.querySelector(":scope > .filter-section");
		let $tools = $(form).find(".alt-emp-tools").first();
		if (!$tools.length) {
			$tools = $(`<div class="alt-emp-tools">
				<button type="button" class="alt-emp-tool alt-emp-columns">${icon("columns", 16)}
					<span>${__("Columns")}</span>${icon("chevron", 14)}</button>
				${report ? "" : `<div class="alt-emp-views" role="group" aria-label="${__("View")}">
					<button type="button" class="alt-emp-view" data-view="List" title="${__("List View")}" aria-pressed="false">${icon("list", 16)}</button>
					<button type="button" class="alt-emp-view" data-view="Image" title="${__("Grid View")}" aria-pressed="false">${icon("grid", 16)}</button>
				</div>`}</div>`);
			$tools.on("click", ".alt-emp-columns", function (e) {
				e.stopPropagation();
				if (report) open_report_columns(listview, this);
				else open_columns(listview, this);
			});
			$tools.on("click", ".alt-emp-view", function () {
				const view = this.dataset.view;
				if (view !== (listview.view_name || "List")) frappe.set_route("List", DT, view);
			});
		}
		// highlight the view on screen (the toolbar is shared by List and Image views)
		const current = listview.view_name === "Image" ? "Image" : "List";
		$tools.find(".alt-emp-view").each(function () {
			const on = this.dataset.view === current;
			this.classList.toggle("is-active", on);
			this.setAttribute("aria-pressed", on ? "true" : "false");
		});
		const host = section || form;
		if (host.lastElementChild !== $tools[0]) host.append($tools[0]);
	}

	// small dropdown under a toolbar button: options (with a search box for long lists), or checkboxes
	function open_menu(anchor, build) {
		const was_open = anchor.classList.contains("is-open");
		close_menus();
		if (was_open) return;
		anchor.classList.add("is-open");
		const menu = document.createElement("div");
		menu.className = "alt-emp-pick";
		menu.addEventListener("click", (e) => e.stopPropagation());
		document.body.appendChild(menu);
		build(menu);
		const r = anchor.getBoundingClientRect();
		const w = menu.offsetWidth;
		menu.style.top = `${r.bottom + 6}px`;
		menu.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - w - 8))}px`;
		const search = menu.querySelector("input[type=search]");
		if (search) search.focus();
	}
	function close_menus() {
		document.querySelectorAll(".alt-emp-pick").forEach((m) => m.remove());
		document.querySelectorAll(".alt-emp-pill.is-open, .alt-emp-columns.is-open").forEach((b) => b.classList.remove("is-open"));
	}
	$(document).on("click.alt_emp_menu_pick keydown.alt_emp_menu_pick", (e) => {
		if (e.type === "keydown" && e.key !== "Escape") return;
		close_menus();
	});
	frappe.router?.on?.("change", close_menus);
	window.addEventListener("resize", close_menus);

	function open_pill(listview, pill, anchor) {
		open_menu(anchor, (menu) => {
			const current = filter_value(listview, pill.field);
			menu.innerHTML = `${pill.search ? `<div class="alt-emp-pick__search">${icon("search", 14)}
				<input type="search" placeholder="${__("Search {0}", [__(pill.label)])}"></div>` : ""}
				<div class="alt-emp-pick__list"><div class="alt-emp-pick__empty">${__("Loading...")}</div></div>`;
			const list = menu.querySelector(".alt-emp-pick__list");
			const pick = (value) => {
				close_menus();
				set_filter(listview, pill.field, value);
			};
			load_options(pill).then((options) => {
				const render = (text) => {
					const q = (text || "").toLowerCase();
					const rows = [["", __("All")], ...options.filter((o) => !q || o.toLowerCase().includes(q)).map((o) => [o, __(o)])];
					list.innerHTML = rows.map(([value, label]) => `<button type="button" class="alt-emp-pick__item${value === current ? " is-active" : ""}"
						data-value="${esc(value)}">${esc(label)}</button>`).join("") ||
						`<div class="alt-emp-pick__empty">${__("No match")}</div>`;
				};
				render("");
				list.addEventListener("click", (e) => {
					const item = e.target.closest(".alt-emp-pick__item");
					if (item) pick(item.dataset.value);
				});
				const input = menu.querySelector("input[type=search]");
				if (input) {
					input.addEventListener("input", () => render(input.value));
					input.addEventListener("keydown", (e) => {
						if (e.key === "Enter") {
							const first = list.querySelector(".alt-emp-pick__item:not([data-value=''])");
							if (first) pick(first.dataset.value);
						}
					});
				}
			});
		});
	}

	function open_columns(listview, anchor) {
		open_menu(anchor, (menu) => {
			menu.classList.add("alt-emp-pick--columns");
			menu.innerHTML = `<div class="alt-emp-pick__title">${__("Show columns")}</div>` +
				COLUMNS.filter((c) => !c.fixed).map((c) => `<label class="alt-emp-pick__check">
					<input type="checkbox" data-key="${c.key}" ${shown(c) ? "checked" : ""}> ${esc(c.label)}</label>`).join("");
			menu.addEventListener("change", async (e) => {
				const key = e.target.dataset.key;
				if (!key) return;
				const p = prefs();
				p[key] = e.target.checked;
				localStorage.setItem(PREFS_KEY, JSON.stringify(p));
				await listview.setup_columns();
				listview.refresh(true);
			});
		});
	}

	// Report View: Columns ▾ lists the columns of the report table itself (ID, Full Name, Image,
	// Department, ...), each with a checkbox. Unticking removes the column and ticking puts it back in
	// its old place, through Frappe's own Report View column calls, which also keep the choice in this
	// user's Report View settings. Columns once in the table stay in the menu (REPORT_COLS_KEY) so a
	// removed one can come back; a column added with Frappe's "Pick Columns" joins the menu. The ID
	// column cannot be removed (Frappe refuses it), so it shows ticked and disabled.
	const REPORT_COLS_KEY = "alt_employee_report_columns";
	// Report View default columns, in this order. Applied once per user (marker below) over whatever
	// columns their Report View settings held; after that their own Columns ▾ choices are kept.
	// Bump REPORT_DEFAULTS_VERSION to put every user back on a changed default set.
	const REPORT_DEFAULT_FIELDS = ["name", "employee_name", "image", "department", "employment_type",
		"designation", "branch", "status", "creation"];
	const REPORT_DEFAULTS_VERSION = 1;

	const ReportView = frappe.views && frappe.views.ReportView;
	if (ReportView && !ReportView.prototype.__alt_employee_report_cols) {
		const set_fields = ReportView.prototype.set_fields;
		ReportView.prototype.set_fields = function () {
			const out = set_fields.apply(this, arguments);
			// a saved custom report (/view/report/<name>) keeps its own columns
			const us = this.view_user_settings || {};
			if (this.doctype === DT && !this.report_name && us.alt_default_cols !== REPORT_DEFAULTS_VERSION) {
				const keep = (this.fields || []).filter((f) => f[0] === "docstatus");
				this.fields = [...REPORT_DEFAULT_FIELDS.map((f) => [f, DT]), ...keep];
				// a copy: view_user_settings is frappe.model.user_settings' own object, and changing it in
				// place would make the save below see "no change" and never reach the server
				this.view_user_settings = { ...us, fields: this.fields, alt_default_cols: REPORT_DEFAULTS_VERSION };
				this.save_view_user_settings({ fields: this.fields, alt_default_cols: REPORT_DEFAULTS_VERSION });
				localStorage.removeItem(REPORT_COLS_KEY);
			}
			return out;
		};
		// ID: "HR-EMP-00075" over the employee's name, in a narrow column; Image: a small round
		// thumbnail instead of the file path
		const build_column = ReportView.prototype.build_column;
		ReportView.prototype.build_column = function (c) {
			const col = build_column.apply(this, arguments);
			if (!col || this.doctype !== DT || this.report_name || (c[1] && c[1] !== DT)) return col;
			if (col.field === "name") {
				col.format = (value, row, column, data) => {
					if (!value) return "";
					const cell = Array.isArray(row) && row.find((r) => r && r.column && r.column.field === "employee_name");
					const name = (cell && cell.content) || (data && data.employee_name) ||
						(frappe.utils.get_link_title && frappe.utils.get_link_title(DT, value)) || "";
					return `<div class="alt-rv-id"><a class="alt-rv-id__no" href="${frappe.utils.get_form_link(DT, value)}">${esc(value)}</a>` +
						(name && name !== value ? `<span class="alt-rv-id__name">${esc(name)}</span>` : "") + "</div>";
				};
			} else if (col.field === "image") {
				col.format = (value) => value
					? `<img class="alt-rv-img" src="${esc(value)}" alt="" loading="lazy">`
					: `<span class="alt-dash">—</span>`;
			}
			return col;
		};
		ReportView.prototype.__alt_employee_report_cols = true;
	}

	// Report View layout: every column as wide as its header label (ID a little wider for
	// "HR-EMP-00075"), then whatever room the card has left is shared out, so the table fills the
	// card without scrolling sideways. Image keeps its thumbnail width; a column the user resized by
	// hand keeps that width. On a screen too narrow for the header widths the table scrolls.
	const RV_MIN = { name: 108, image: 40, employee_name: 110, status: 64, creation: 92 };
	const RV_NO_GROW = ["image"];
	function header_need(dt, col) {
		const host = dt.header.querySelector(`.dt-cell__content--header-${col.colIndex}`);
		if (!host) return 0;
		const range = document.createRange();
		let w = 0;
		host.childNodes.forEach((n) => {
			if (n.nodeType === 1 && n.matches(".dt-dropdown, .dt-cell__resize-handle, .sort-indicator")) return;
			if (n.nodeType === 1 && n.matches(".at-alpha-trigger")) {
				w += n.offsetWidth + 8; // alphaFilter.js: label -> button gap
				return;
			}
			range.selectNodeContents(n);
			w += range.getBoundingClientRect().width;
		});
		return Math.ceil(w) + 4;
	}
	function fit_report_columns(listview) {
		const dt = listview.datatable;
		if (!dt || !dt.datamanager || !dt.style || !dt.datatableWrapper || !dt.header) return;
		const head_row = dt.header.querySelector(".dt-row");
		if (!head_row || !dt.datatableWrapper.clientWidth) return;
		const cols = dt.datamanager.getColumns().filter((c) => !["_checkbox", "_rowIndex"].includes(c.id));
		if (!cols.length) return;
		const resized = (c) => !!(dt.resizedColumnWidths && dt.resizedColumnWidths.has && dt.resizedColumnWidths.has(c.id));
		// what the row takes besides the columns' content widths: checkbox column, cell padding
		const cells = Array.from(head_row.children).reduce((s, el) => s + el.offsetWidth, 0);
		const overhead = cells - cols.reduce((s, c) => s + (c.width || 0), 0);
		const avail = dt.datatableWrapper.clientWidth - overhead - 2;

		const base = cols.map((c) => resized(c) ? c.width : Math.max(RV_MIN[c.field] || 60, header_need(dt, c)));
		const grow = cols.map((c) => !resized(c) && !RV_NO_GROW.includes(c.field));
		const grow_total = base.reduce((s, w, i) => s + (grow[i] ? w : 0), 0);
		let extra = Math.max(0, avail - base.reduce((s, w) => s + w, 0));
		const last = grow.lastIndexOf(true);
		const widths = base.map((w, i) => {
			if (!grow[i] || !grow_total) return w;
			const add = i === last ? extra : Math.floor((avail - base.reduce((s, b) => s + b, 0)) * w / grow_total);
			const a = Math.max(0, Math.min(add, extra));
			extra -= a;
			return w + a;
		});
		let changed = false;
		cols.forEach((c, i) => {
			if (c.width !== widths[i]) {
				dt.datamanager.updateColumn(c.colIndex, { width: widths[i] });
				changed = true;
			}
		});
		if (!changed) return;
		dt.style.refreshColumnWidth();
		dt.style.setBodyStyle();
	}
	function schedule_fit(listview) {
		if (listview.view_name !== "Report" || listview.doctype !== DT || listview.report_name) return;
		requestAnimationFrame(() => requestAnimationFrame(() => fit_report_columns(listview)));
		// once more after alphaFilter.js has put its "All ▾" button in the Full Name header
		setTimeout(() => fit_report_columns(listview), 400);
		if (!listview.__alt_fit_resize) {
			listview.__alt_fit_resize = true;
			let t;
			$(window).on("resize.alt_emp_report", () => {
				clearTimeout(t);
				t = setTimeout(() => cur_list === listview && fit_report_columns(listview), 150);
			});
		}
	}
	function report_menu_columns(listview) {
		let known = [];
		try {
			known = JSON.parse(localStorage.getItem(REPORT_COLS_KEY) || "[]") || [];
		} catch (e) {
			known = [];
		}
		const key = (c) => `${c.doctype}:${c.field}`;
		const current = (listview.columns || [])
			.filter((c) => c.docfield && c.field && !String(c.field).startsWith("_"))
			.map((c) => ({ field: c.field, doctype: c.docfield.parent || DT, label: c.name || c.content || c.field }));
		// the table's order first, then the removed ones where they were
		const out = [];
		const seen = new Set();
		let at = 0;
		known.forEach((k) => {
			const i = current.findIndex((c) => key(c) === key(k));
			if (i === -1) {
				if (!seen.has(key(k))) out.push(k), seen.add(key(k));
				return;
			}
			for (; at <= i; at++) if (!seen.has(key(current[at]))) out.push(current[at]), seen.add(key(current[at]));
		});
		current.forEach((c) => !seen.has(key(c)) && (out.push(c), seen.add(key(c))));
		localStorage.setItem(REPORT_COLS_KEY, JSON.stringify(out));
		return out;
	}

	function open_report_columns(listview, anchor) {
		open_menu(anchor, (menu) => {
			menu.classList.add("alt-emp-pick--columns");
			const cols = report_menu_columns(listview);
			const in_table = (c) => (listview.fields || []).some((f) => f[0] === c.field && (f[1] || DT) === c.doctype);
			menu.innerHTML = `<div class="alt-emp-pick__title">${__("Show columns")}</div>` +
				cols.map((c, i) => `<label class="alt-emp-pick__check">
					<input type="checkbox" data-i="${i}" ${in_table(c) ? "checked" : ""} ${c.field === "name" ? "disabled" : ""}>
					${esc(c.label)}</label>`).join("");
			menu.addEventListener("change", (e) => {
				const c = cols[cint(e.target.dataset.i)];
				if (!c || c.field === "name") return;
				if (!e.target.checked) {
					const column = (listview.columns || []).find((col) => col.field === c.field && (col.docfield?.parent || DT) === c.doctype);
					if (column) listview.remove_column_from_datatable(column);
					return;
				}
				if (in_table(c)) return;
				// back in its old place: after the nearest column before it that is still in the table
				let index = 0;
				for (let i = cols.indexOf(c) - 1; i >= 0; i--) {
					const prev = cols[i];
					const at = listview.fields.findIndex((f) => f[0] === prev.field && (f[1] || DT) === prev.doctype);
					if (at !== -1) {
						index = at + 1;
						break;
					}
				}
				listview.add_column_to_datatable(c.field, c.doctype, index);
			});
		});
	}

	function add_style() {
		if (document.getElementById("alt-emp-list-style")) return;
		$(`<style id="alt-emp-list-style">
			/* KPI cards */
			.alt-emp-cards{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:0 0 14px}
			@media (max-width:991px){.alt-emp-cards{grid-template-columns:repeat(2,minmax(0,1fr))}}
			.alt-emp-card{--tone:var(--gray-600,#475569);--tone-bg:var(--gray-100,#f1f5f9);--tone-tint:var(--fg-color,#fff);
				display:flex;justify-content:space-between;align-items:flex-start;gap:8px;text-align:left;
				padding:14px 16px;border:1px solid var(--border-color,#e2e8f0);border-radius:12px;
				background:var(--card-bg,var(--fg-color,#fff));cursor:pointer;box-shadow:none;
				transition:border-color .15s,background-color .15s}
			.alt-emp-card:hover{border-color:color-mix(in srgb,var(--tone) 45%,var(--border-color,#e2e8f0))}
			.alt-emp-card.is-selected{border-color:var(--tone);background:var(--tone-tint);
				box-shadow:0 0 0 1px var(--tone) inset}
			.alt-tone-green{--tone:#10b981;--tone-bg:#ecfdf5;--tone-tint:#f0fdf4}
			.alt-tone-amber{--tone:#f59e0b;--tone-bg:#fffbeb;--tone-tint:#fffbeb}
			.alt-tone-blue{--tone:#3b82f6;--tone-bg:#eff6ff;--tone-tint:#f5f9ff}
			.alt-tone-rose{--tone:#f43f5e;--tone-bg:#fff1f2;--tone-tint:#fff5f6}
			.alt-tone-neutral.is-selected{--tone:#64748b;--tone-tint:#f8fafc}
			[data-theme="dark"] .alt-emp-card{--tone-tint:color-mix(in srgb,var(--tone) 10%,var(--fg-color));
				--tone-bg:color-mix(in srgb,var(--tone) 18%,transparent)}
			.alt-emp-card-label{font-size:12px;color:var(--text-muted)}
			.alt-emp-card-count{font-size:22px;font-weight:700;color:var(--heading-color,var(--text-color));line-height:1.3}
			.alt-emp-card-sub{font-size:11px;color:var(--text-light);min-height:14px}
			.alt-emp-card-icon{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;
				border-radius:10px;flex:none;background:var(--tone-bg);color:var(--tone)}

			/* table toolbar: search | pills ... Advanced Filter | Columns | List / Grid */
			.list-page-form .alt-emp-pills{display:flex;align-items:center;gap:8px;flex:none;margin-right:auto}
			html body .page-container .list-page-form:has(.alt-emp-pills){gap:8px;flex-wrap:wrap !important;align-items:center;
				max-width:100%;row-gap:10px}
			html body .page-container .list-page-form:has(.alt-emp-pills) > .at-list-search{flex:0 1 230px;min-width:160px;width:auto;max-width:230px}
			html body .page-container .list-page-form:has(.alt-emp-pills) > .filter-section{margin-left:auto;flex:none}
			html body .page-container .list-page-form .filter-section:has(.alt-emp-tools){gap:8px;align-items:center}
			html body .page-container .list-page-form:has(.alt-emp-pills){align-content:flex-start}
			/* tablet: search | pills | buttons on one row, wrapping only when out of room (no full-width search) */
			@media (min-width:768px) and (max-width:1199.98px){
				html body .page-container .list-page-form:has(.alt-emp-pills) > .at-list-search{order:0;flex:0 1 260px;min-width:200px;max-width:300px}
				html body .page-container .list-page-form:has(.alt-emp-pills) > .alt-emp-pills{order:1;flex-wrap:wrap}
				html body .page-container .list-page-form:has(.alt-emp-pills) > .filter-section{order:2;margin-left:auto !important}
			}
			/* phone: search, then pills, then buttons, each on its own row */
			@media (max-width:767.98px){
				html body .page-container .list-page-form:has(.alt-emp-pills) > .at-list-search{order:-1;flex:1 1 100%;max-width:none;min-height:36px}
				html body .page-container .list-page-form:has(.alt-emp-pills) > .at-list-search .at-list-search__input{height:36px !important}
				html body .page-container .list-page-form:has(.alt-emp-pills) > .alt-emp-pills{order:1;flex:1 1 100%;flex-wrap:wrap}

			}
			.alt-emp-pill__text{max-width:170px;overflow:hidden;text-overflow:ellipsis}
			.alt-emp-pill,.alt-emp-tool{display:inline-flex;align-items:center;gap:6px;height:34px;padding:0 10px;
				border:1px solid var(--border-color,#e2e8f0);border-radius:8px;background:var(--control-bg,var(--fg-color,#fff));
				color:var(--text-color);font-size:13px;font-weight:500;white-space:nowrap;cursor:pointer}
			.alt-emp-pill:hover,.alt-emp-tool:hover,.alt-emp-pill.is-open,.alt-emp-tool.is-open{border-color:var(--gray-400,#94a3b8)}
			.alt-emp-pill.is-set{border-color:#10b981;background:#f0fdf4;color:#047857}
			[data-theme="dark"] .alt-emp-pill.is-set{background:color-mix(in srgb,#10b981 14%,transparent);color:#6ee7b7}
			.alt-emp-pill svg,.alt-emp-tool svg{flex:none;opacity:.7}
			.alt-emp-tools{display:flex;align-items:center;gap:8px}
			.alt-emp-views{display:inline-flex;border:1px solid var(--border-color,#e2e8f0);border-radius:8px;overflow:hidden}
			.alt-emp-view{display:inline-flex;align-items:center;justify-content:center;width:34px;height:32px;border:0;
				background:var(--control-bg,var(--fg-color,#fff));color:var(--text-muted);cursor:pointer}
			.alt-emp-view + .alt-emp-view{border-left:1px solid var(--border-color,#e2e8f0)}
			.alt-emp-view.is-active{background:var(--gray-100,#f1f5f9);color:var(--text-color)}
			.alt-emp-pick{position:fixed;z-index:1060;min-width:200px;max-width:320px;padding:4px;
				background:var(--fg-color,#fff);border:1px solid var(--border-color,#e2e8f0);border-radius:10px;
				box-shadow:0 8px 24px rgba(15,23,42,.12)}
			.alt-emp-pick__search{display:flex;align-items:center;gap:6px;margin:2px 2px 4px;padding:0 8px;
				border:1px solid var(--border-color,#e2e8f0);border-radius:7px;color:var(--text-muted)}
			.alt-emp-pick__search input{flex:1;min-width:0;height:30px;border:0;outline:0;background:transparent;
				color:var(--text-color);font-size:13px}
			.alt-emp-pick__list{max-height:280px;overflow-y:auto}
			.alt-emp-pick__item{display:block;width:100%;padding:7px 10px;border:0;border-radius:6px;background:transparent;
				color:var(--text-color);font-size:13px;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
			.alt-emp-pick__item:hover,.alt-emp-pick__item.is-active{background:var(--gray-100,#f1f5f9)}
			.alt-emp-pick__item.is-active{font-weight:600}
			.alt-emp-pick__empty{padding:8px 10px;color:var(--text-muted);font-size:12px}
			.alt-emp-pick__title{padding:6px 10px 4px;color:var(--text-muted);font-size:11px;font-weight:600;
				text-transform:uppercase;letter-spacing:.04em}
			.alt-emp-pick__check{display:flex;align-items:center;gap:8px;margin:0;padding:7px 10px;border-radius:6px;
				font-size:13px;font-weight:400;color:var(--text-color);cursor:pointer}
			.alt-emp-pick__check:hover{background:var(--gray-100,#f1f5f9)}

			/* cells */
			/* Report View: ID over name, image thumbnail */
			.alt-rv-id{display:flex;flex-direction:column;justify-content:center;min-width:0;line-height:1.3}
			.alt-rv-id > *{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
			.datatable a.alt-rv-id__no{font-weight:600;color:var(--text-color);text-decoration:none}
			.datatable a.alt-rv-id__no:hover{color:var(--primary,#2490ef);text-decoration:underline}
			.alt-rv-id__name{font-size:12px;color:var(--text-muted)}
			.alt-rv-img{display:block;width:32px;height:32px;border-radius:50%;object-fit:cover;background:var(--gray-100,#f1f5f9)}
			.alt-dash{color:var(--text-light,#94a3b8)}
			.alt-two{display:flex;flex-direction:column;min-width:0;line-height:1.35}
			.alt-two__main{font-weight:600;color:var(--text-color)}
			.alt-two__sub{font-size:12px;color:var(--text-muted)}
			.alt-rt{display:flex;align-items:center;gap:12px;min-width:0;max-width:100%}
			.alt-rt__av{display:inline-flex;align-items:center;justify-content:center;flex:none;width:34px;height:34px;
				border-radius:50%;font-size:12px;font-weight:600;line-height:1}
			.alt-rt__text{display:flex;flex-direction:column;min-width:0;line-height:1.3}
			.frappe-list .alt-rt a.alt-rt__name{color:var(--at-text-strong,var(--text-color));font-weight:600;text-decoration:none}
			.frappe-list .alt-rt a.alt-rt__name:hover{color:var(--primary,#2490ef);text-decoration:underline}
			.alt-rt__id{font-size:12px;font-weight:400;color:var(--at-text-muted,var(--text-muted))}
			.frappe-list .list-row-col[data-fieldname="reports_to"]{overflow:hidden}
			.frappe-list .list-row-col:is([data-fieldname="designation"],[data-fieldname="branch"],[data-fieldname="grade"]){overflow:hidden}
			.alt-av-0{background:#e0f2fe;color:#0369a1}.alt-av-1{background:#dcfce7;color:#15803d}
			.alt-av-2{background:#fef3c7;color:#b45309}.alt-av-3{background:#fce7f3;color:#be185d}
			.alt-av-4{background:#ede9fe;color:#6d28d9}.alt-av-5{background:#e0e7ff;color:#4338ca}
			[data-theme="dark"] [class*="alt-av-"]{filter:saturate(.8) brightness(.9)}
			html body .page-container .frappe-list .at-subj__avatar[class*="alt-av-"]{font-size:12px;font-weight:600}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-0{background:#e0f2fe !important;color:#0369a1 !important}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-1{background:#dcfce7 !important;color:#15803d !important}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-2{background:#fef3c7 !important;color:#b45309 !important}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-3{background:#fce7f3 !important;color:#be185d !important}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-4{background:#ede9fe !important;color:#6d28d9 !important}
			html body .page-container .frappe-list :is(.at-subj__avatar,.alt-rt__av).alt-av-5{background:#e0e7ff !important;color:#4338ca !important}
			html body .page-container .frappe-list .alt-emp-dots{border:0 !important;background:transparent !important;
				box-shadow:none !important;color:var(--text-muted) !important}
			html body .page-container .frappe-list .alt-emp-dots:hover{background:var(--gray-100,#f1f5f9) !important;
				color:var(--text-color) !important}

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
