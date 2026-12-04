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
				<div class="alt-emp-actions">
					<button type="button" class="btn btn-xs btn-default alt-emp-dots"
						aria-label="${__("Actions")}">&#8942;</button>
				</div>`);
			$cell.on("click", ".alt-emp-dots", function (e) {
				e.preventDefault();
				e.stopPropagation();
				alt_toggle_menu(this, name, listview);
			});
			// keep the row click (open form) from firing on the cell
			$cell.on("click", (e) => e.stopPropagation());
			$row.find(".level-left").first().append($cell);
		});

		alt_set_actions_width(listview, alt_actions_width);
	}

	// Row menu items, in order. Each shows only when it applies to the row and the user may do it.
	const ALT_ROW_ITEMS = [
		{ act: "view", label: __("View Details"), show: () => true },
		{ act: "suspend", label: __("Suspend User"), show: (r) => alt_is_hr() && !["Suspended", "Left"].includes(r.status) },
		{ act: "deactivate", label: __("Deactivate User"), show: (r) => alt_is_hr() && !["Inactive", "Left"].includes(r.status) },
		{ act: "activate", label: __("Activate User"), show: (r) => alt_is_hr() && ["Suspended", "Inactive"].includes(r.status) },
		{ act: "salary", label: __("Create Salary Structure"), show: () => frappe.model.can_create("Salary Structure Assignment") },
		{ act: "shift", label: __("Change Shift"), show: () => frappe.model.can_create("Shift Assignment") },
		{ act: "uniform", label: __("Issue Uniform"), show: (r) => r.status === "Active" && frappe.model.can_create("Employee Uniform Issue") },
	];

	// The menu is placed on <body>, under the clicked button: inside the list row it was cut off.
	function alt_toggle_menu(button, name, listview) {
		const $open = $(".alt-emp-menu");
		const same = $open.length && $open.data("name") === name;
		$open.remove();
		if (same) return;

		const row = (listview.data || []).find((d) => d.name === name) || { name };
		const items = ALT_ROW_ITEMS.filter((item) => item.show(row));
		const $menu = $(`<ul class="dropdown-menu alt-emp-menu show" role="menu"></ul>`)
			.data("name", name)
			.append(
				items.map((item) =>
					$(`<li><a class="dropdown-item" role="menuitem" href="#"></a></li>`)
						.find("a")
						.text(item.label)
						.attr("data-act", item.act)
						.end()
				)
			)
			.appendTo(document.body);

		const rect = button.getBoundingClientRect();
		const width = $menu.outerWidth();
		const height = $menu.outerHeight();
		const below = rect.bottom + 4 + height <= window.innerHeight;
		$menu.css({
			position: "fixed",
			zIndex: 1050,
			top: below ? rect.bottom + 4 : Math.max(8, rect.top - 4 - height),
			left: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)),
		});

		$menu.on("click", ".dropdown-item", function (e) {
			e.preventDefault();
			e.stopPropagation();
			$menu.remove();
			alt_row_action($(this).data("act"), name, listview);
		});
	}

	function alt_row_action(act, name, listview) {
		const row = (listview.data || []).find((d) => d.name === name) || { name };
		if (act === "view") {
			frappe.set_route("Form", "Employee", name);
		} else if (act === "hub") {
			window.alt_open_hub = name;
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
	// Employee Hub: after the Employee form refreshes, switch to its Connections tab
	$(document).on("form-refresh", (e, frm) => {
		if (!frm || frm.doctype !== "Employee" || window.alt_open_hub !== frm.docname) return;
		let n = 0;
		const iv = setInterval(() => {
			const tab = (frm.layout.tabs || []).find((t) => t.df.fieldname === "connections_tab");
			if (tab) {
				tab.show();
				tab.tab_link.find(".nav-link").trigger("click");
			}
			if (++n >= 10) {
				clearInterval(iv);
				window.alt_open_hub = null;
			}
		}, 300);
	});
})();


// Employee list: row click -> Employee Hub (old form stays available)
(function () {
	frappe.listview_settings['Employee'] = frappe.listview_settings['Employee'] || {};
	const prev = frappe.listview_settings['Employee'].onload;

	frappe.listview_settings['Employee'].onload = function (listview) {
		if (prev) prev.apply(this, arguments);
		if (listview._ehub_bound) return;
		listview._ehub_bound = true;

		listview.$result[0].addEventListener('click', function (ev) {
			if (ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
			if (ev.target.closest('.list-row-checkbox, input, button, .btn, .dropdown-menu')) return;
			const row = ev.target.closest('.list-row');
			if (!row) return;
			const link = row.querySelector('a[href*="/employee/"]');
			const name = link && decodeURIComponent(link.getAttribute('href').split('/employee/').pop().split(/[?#]/)[0]);
			if (!name) return;
			ev.preventDefault();
			ev.stopPropagation();
			frappe.set_route('employee-hub', name);
		}, true);
	};
	// close the row menu on any other click, on scroll and when leaving the page
	$(document).on("click.alt_emp_menu", () => $(".alt-emp-menu").remove());
	window.addEventListener("scroll", () => $(".alt-emp-menu").remove(), true);
	frappe.router?.on?.("change", () => $(".alt-emp-menu").remove());
})();