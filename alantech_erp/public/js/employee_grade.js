// Employee Grade form (ClickUp 14yr2e586v1).
// * Sub Bands table and Employee Category: only enabled Sub Bands / Employee Categories.
// * Design layer on top of alantech_branding's global form design (globalTabDesign.js):
//   - card heads: icons, the Default Base Pay note, the Grade Code chip, the sub band count and
//     an Add Row button (registered in frappe.ui.form.at_section_heads, drawn by the branding app);
//   - Level / Band: Links to the Employee Level / Employee Band masters (HR can add more); Band
//     follows the Level (the Level's own Band, read only); a new Level typed as L<n> is created
//     with Band B<n>;
//   - PDF Level (L1-L10) picked: Employee Category, Minimum and Maximum Gross set from the PDF,
//     and the Sub Bands A to E (filled when empty, replaced after a confirm);
//   - Minimum / Maximum Gross against the sub bands: a "Sync" link beside Maximum Gross and a
//     warning with a one-click fix when the range does not cover the sub bands. The server
//     still only warns (setup/employee_grade.py validate_gross_range); this does not block Save;
//   - Sub Bands table: a Progression Scale column (each gross amount against the highest) and a
//     footer with the step between sub bands and their spread;
// * ClickUp 14yr2e597h6:
//   - Level (and the Band that follows it) is mandatory on every grade, saved ones too;
//   - duplicates shown at once, without Save: a Level another grade has (get_level_defaults
//     used_by) and a Sub Band already in another row are refused with a message and cleared;
//   - one Add Row: the green one at the section head opens the same row editor as the table's own
//     Add Row (grid_row_views.js; in the new-grade drawer, the cards' add), which is hidden here;
//   - each Sub Bands row has a delete icon that asks "Are you sure you want to delete this row?"
//     (grid_row_views.js / drawer_table_cards.js option row_delete).
// * ClickUp 14yr2e59611:
//   - Employee Category, Minimum Gross and Default Salary Structure are mandatory (server:
//     setup/employee_grade.py); a new grade starts with the "Default Salary Structure" when it is
//     submitted and active (setup/default_salary_structure.py);
//   - Employee Category dropdown lists every enabled category, one on another grade described
//     "Used by grade L3-B3"; picking it is refused at once and the field cleared;
//   - Close button on a saved grade (back to the list; unsaved changes asked first). A new grade
//     opens in the drawer, which has its own Close (form_drawer.js);
//   - the Linked HR Workflows side panel (and Frappe's Connections links) replaced by one small
//     Connections button with the counts;
//   - Delete: the confirmation shows at once (Frappe first waited for get_linked_docs_to_delete,
//     useless here: a grade an employee still uses is refused by the server's link check), and
//     after deleting the list opens in the page (Frappe's history.back() reloaded the whole page,
//     a white screen, when the grade was opened from a link or after a reload).
// Apart from the second Add Row and the Connections panel, nothing is hidden or moved.
(() => {
	const DT = "Employee Grade";
	const TABLE = "alt_sub_bands";
	const ICON = (path) =>
		`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
	const ICONS = {
		wallet: '<rect x="2" y="5" width="20" height="15" rx="2"/><path d="M16 12h2M2 9h20"/>',
		layers: '<path d="m12 2 10 5-10 5L2 7l10-5Z"/><path d="m2 12 10 5 10-5"/><path d="m2 17 10 5 10-5"/>',
		table: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/>',
		plus: '<path d="M12 5v14M5 12h14"/>',
		alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
	};
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const money = (frm, v) => format_currency(v, frm.doc.currency);

	// Connections: doctype, the grade's field on it, extra list filters (hrms employee_grade_dashboard.py)
	const LINKS = [
		{ dt: "Employee", field: "grade", filters: { status: "Active" } },
		{ dt: "Employee Onboarding Template", field: "employee_grade" },
		{ dt: "Employee Separation Template", field: "employee_grade" },
	];

	/* ------------------------------------------------------------ card heads */
	frappe.ui.form.at_section_heads = frappe.ui.form.at_section_heads || {};
	frappe.ui.form.at_section_heads[DT] = {
		// the standard fields come first, in an unnamed section
		"@default_salary_structure": {
			title: "Salary Structure Info",
			icon: ICON(ICONS.wallet),
			aside: (frm, $slot) => $slot.append(`<span class="alt-gb-note">${esc(__("Base pay pre-fills new job offers"))}</span>`),
		},
		alt_band_section: {
			icon: ICON(ICONS.layers),
			aside: (frm, $slot) =>
				$slot.append(`<span class="alt-gb-code">${esc(__("Grade Code:"))} <b>${esc(grade_code(frm))}</b></span>`),
		},
		alt_sub_bands_section: {
			icon: ICON(ICONS.table),
			badge: (frm) => sub_band_badge(frm),
			aside: (frm, $slot) => {
				if (frm.get_field(TABLE)?.grid?.is_editable?.() === false) return;
				$(`<button type="button" class="btn btn-xs alt-gb-addrow">${ICON(ICONS.plus)} ${esc(__("Add Row"))}</button>`)
					.on("click", () => add_row(frm))
					.appendTo($slot);
			},
		},
	};

	// the green Add Row does what the table's own (now hidden) Add Row does: on the page the row
	// editor of grid_row_views.js opens on the new row; in the new-grade drawer the cards' add
	function add_row(frm) {
		const grid = frm.get_field(TABLE)?.grid;
		if (!grid) return;
		const $own = $(grid.wrapper).closest(".frappe-control").find(".alt-tc__add, .alt-rv-add").first();
		if ($own.length) return $own.trigger("click");
		grid.add_new_row(null, null, true, null, true);
	}

	// per-row delete with a confirmation, in the page grid and in the drawer cards
	(frappe.ui.form.alt_row_views ||= {})["Employee Grade Sub Band"] = {
		...(frappe.ui.form.alt_row_views["Employee Grade Sub Band"] || {}),
		row_delete: true,
	};

	function grade_code(frm) {
		if (!frm.is_new()) return frm.doc.name;
		const parts = [frm.doc.alt_level, frm.doc.alt_band].map((v) => (v || "").trim()).filter(Boolean);
		return parts.join("-") || "—";
	}

	function sub_band_badge(frm) {
		const n = (frm.doc[TABLE] || []).length;
		return n === 1 ? __("1 sub band") : __("{0} sub bands", [n]);
	}

	/* ------------------------------------------------------------ sub bands */
	function amounts(frm) {
		return (frm.doc[TABLE] || []).map((r) => flt(r.gross_amount)).filter((v) => v > 0);
	}

	function stats(frm) {
		const list = amounts(frm);
		if (!list.length) return null;
		const sorted = [...list].sort((a, b) => a - b);
		const steps = sorted.slice(1).map((v, i) => v - sorted[i]);
		const even = steps.length && steps.every((s) => Math.abs(s - steps[0]) < 0.005);
		return {
			low: sorted[0],
			high: sorted[sorted.length - 1],
			step: steps.length ? (even ? steps[0] : steps.reduce((a, b) => a + b, 0) / steps.length) : null,
			even,
		};
	}

	// Progression Scale: a cell after the Sub Band column, in the header and in every row
	function scale_cell(header) {
		const label = header ? `<div class="static-area ellipsis">${esc(__("Progression Scale"))}</div>` : "";
		return $(`<div class="col grid-static-col alt-gb-scale" style="flex: 1 0 140px; width: 140px;">${label}</div>`);
	}

	function place_cell($row, header) {
		if (!$row || !$row.length) return null;
		let $cell = $row.children(".alt-gb-scale");
		if (!$cell.length) {
			const $after = $row.children('[data-fieldname="sub_band"]');
			if (!$after.length) return null;
			$cell = scale_cell(header).insertAfter($after);
		}
		return $cell;
	}

	function paint_row(frm, grid_row, high) {
		const $cell = place_cell(grid_row.row, false);
		if (!$cell) return;
		const pct = high ? Math.max(0, Math.min(100, (flt(grid_row.doc?.gross_amount) / high) * 100)) : 0;
		let $bar = $cell.children(".alt-gb-bar");
		if (!$bar.length) $bar = $('<div class="alt-gb-bar"><span></span></div>').appendTo($cell);
		$bar.children("span").css("width", `${pct}%`);
		$bar.attr("title", high ? __("{0}% of the highest sub band", [Math.round(pct)]) : "");
	}

	function paint_grid(frm) {
		const grid = frm.get_field(TABLE)?.grid;
		if (!grid) return;
		const s = stats(frm);
		place_cell(grid.header_row?.row, true);
		// the (hidden) search row keeps its columns under the header's
		const $search = grid.header_search?.row;
		if ($search?.length && !$search.children(".alt-gb-scale").length) {
			$search.children('[data-fieldname="sub_band"]').after(scale_cell(false));
		}
		(grid.grid_rows || []).forEach((row) => paint_row(frm, row, s ? s.high : 0));

		const $bar = grid.wrapper.find(".grid-footer .grid-bulk-actions");
		let $sum = grid.wrapper.find(".alt-gb-summary");
		if (!$sum.length) $sum = $('<div class="alt-gb-summary"></div>').prependTo($bar);
		$sum.html(
			s
				? [
						s.step != null &&
							`${esc(s.even ? __("Step increment") : __("Average step"))}: <b>${esc(money(frm, s.step))}</b>`,
						`${esc(__("Spread"))}: <b>${esc(money(frm, s.low))} – ${esc(money(frm, s.high))}</b>`,
				  ]
						.filter(Boolean)
						.join(" · ")
				: ""
		);
		$(frm.wrapper).find(".at-gtd-sec__badge").filter((i, el) => $(el).closest(".form-section").find(`[data-fieldname="${TABLE}"]`).length).text(sub_band_badge(frm));
	}

	/* ---------------------------------------------------- gross range checks */
	function paint_range(frm) {
		const s = stats(frm);
		const max_field = frm.get_field("alt_max_gross");
		const min_field = frm.get_field("alt_min_gross");
		if (!max_field || !min_field) return;
		const can_edit = !!frm.perm?.[0]?.write;
		const low = flt(frm.doc.alt_min_gross);
		const high = flt(frm.doc.alt_max_gross);

		// "Sync from Sub Bands" beside the Maximum Gross label
		const $label = max_field.$wrapper.find(".control-label").first();
		let $sync = max_field.$wrapper.find(".alt-gb-sync");
		if (s && can_edit) {
			if (!$sync.length) {
				$sync = $('<a class="alt-gb-sync" role="button"></a>').on("click", (e) => {
					e.preventDefault();
					const now = stats(frm);
					if (now) frm.set_value("alt_max_gross", now.high);
				});
				$label.after($sync);
			}
			$sync.text(__("Sync from Sub Bands ({0})", [money(frm, s.high)])).toggle(high !== s.high);
		} else {
			$sync.remove();
		}

		// warnings: the range must cover the sub bands. A blank Maximum Gross means no upper limit.
		const issues = [];
		if (s && high && high < s.high) {
			issues.push({
				field: "alt_max_gross",
				text: __("{0} is lower than the highest Sub Band ({1}).", [
					`<b>${esc(__("Maximum Gross"))} (${esc(money(frm, high))})</b>`,
					`<b>${esc(money(frm, s.high))}</b>`,
				]),
				fix: s.high,
			});
		}
		if (s && low && low > s.low) {
			issues.push({
				field: "alt_min_gross",
				text: __("{0} is higher than the lowest Sub Band ({1}).", [
					`<b>${esc(__("Minimum Gross"))} (${esc(money(frm, low))})</b>`,
					`<b>${esc(money(frm, s.low))}</b>`,
				]),
				fix: s.low,
			});
		}
		max_field.$wrapper.toggleClass("alt-gb-warn", issues.some((i) => i.field === "alt_max_gross"));
		min_field.$wrapper.toggleClass("alt-gb-warn", issues.some((i) => i.field === "alt_min_gross"));

		// one box, a full-width item of the section's field grid, after Maximum Gross
		const $body = max_field.$wrapper.closest(".section-body");
		let $box = $body.children(".alt-gb-alert");
		if (!issues.length) {
			$box.remove();
			return;
		}
		if (!$box.length) $box = $('<div class="alt-gb-alert" role="alert"></div>').appendTo($body);
		$box.empty();
		issues.forEach((issue) => {
			const $line = $(`<div class="alt-gb-alert__line">${ICON(ICONS.alert)}<span class="alt-gb-alert__text">${issue.text}</span></div>`);
			if (can_edit) {
				$(`<button type="button" class="btn btn-xs alt-gb-alert__fix"></button>`)
					.text(__("Fix to {0}", [money(frm, issue.fix)]))
					.on("click", () => frm.set_value(issue.field, issue.fix))
					.appendTo($line);
			}
			$box.append($line);
		});
	}

	/* ------------------------------------------------- linked HR workflows */
	// one small "Connections" button instead of the side panel (ClickUp 14yr2e59611): a dropdown
	// with each linked doctype and its count; it opens that list filtered on the grade
	function add_connections(frm) {
		if (frm.is_new()) return;
		const grade = frm.doc.name;
		const label = __("Connections");
		const links = LINKS.filter((l) => frappe.model.can_read(l.dt)).map((l) => ({
			...l,
			filters: { [l.field]: grade, ...(l.filters || {}) },
		}));
		// all counts first, so the items keep their order
		Promise.all(links.map((l) => frappe.db.count(l.dt, { filters: l.filters }))).then((counts) => {
			if (frm.doc.name !== grade) return;
			links.forEach((l, i) =>
				frm.add_custom_button(`${__(l.dt)} (${cint(counts[i])})`, () => frappe.set_route("List", l.dt, l.filters), label)
			);
		});
	}

	// Close (ClickUp 14yr2e59611): back to the Employee Grade list; unsaved changes are asked first
	// and dropped, so the grade opens as saved next time
	function add_close(frm) {
		if (frm.is_new()) return frm.page.clear_secondary_action();
		frm.page.set_secondary_action(__("Close"), () => close_form(frm));
	}

	function close_form(frm) {
		const leave = () => frappe.set_route("List", DT);
		if (!frm.is_dirty()) return leave();
		frappe.confirm(__("Discard the unsaved changes to {0}?", [`<b>${esc(frm.doc.name)}</b>`]), () => {
			frappe.model.remove_from_locals(frm.doctype, frm.docname);
			leave();
		});
	}

	// a new grade starts with the "Default Salary Structure" (when submitted and active); HR may pick another
	const DEFAULT_STRUCTURE = "Default Salary Structure";
	function default_structure(frm) {
		if (!frm.is_new() || frm.doc.default_salary_structure) return;
		frappe.db
			.get_value("Salary Structure", { name: DEFAULT_STRUCTURE, docstatus: 1, is_active: "Yes" }, "name")
			.then((r) => {
				if (r.message?.name && frm.is_new() && !frm.doc.default_salary_structure) {
					frm.set_value("default_salary_structure", r.message.name);
				}
			});
	}

	// Delete (ClickUp 14yr2e59611): Frappe's confirmation at once, without the linked documents
	// lookup first; after deleting, after_delete opens the list (no history.back page reload)
	function quick_delete(frm) {
		frm.savetrash = function () {
			this.validate_form_action("Delete");
			frappe.model.delete_doc(this.doctype, this.docname, () => this._after_delete());
		};
	}

	/* ------------------------------------------------- level: PDF defaults */
	// Level picked: Band, Employee Category, Minimum and Maximum Gross from the PDF
	// (setup/employee_grade.py PDF_LEVELS). HR may change them afterwards.
	function fill_from_level(frm) {
		const level = frm.doc.alt_level;
		if (!level) return;
		frappe
			.call({
				method: "alantech_erp.setup.employee_grade.get_level_defaults",
				args: { level, grade: frm.is_new() ? null : frm.doc.name },
			})
			.then((r) => {
				const values = r.message;
				if (!values || frm.doc.alt_level !== level) return;
				if (values.used_by) {
					// duplicate Level + Band: refused at once, not on Save (ClickUp 14yr2e597h6)
					frm.set_value("alt_level", "");
					frappe.msgprint({
						title: __("Duplicate Level and Band"),
						indicator: "red",
						message: __("Level {0} and Band {1} are already used by grade {2}. Pick another Level.", [
							`<b>${esc(level)}</b>`,
							`<b>${esc(values.alt_band || "-")}</b>`,
							`<b>${esc(values.used_by)}</b>`,
						]),
					});
					return;
				}
				const rows = values[TABLE] || [];
				delete values[TABLE];
				Object.keys(values).forEach((field) => values[field] == null && delete values[field]);
				frm.set_value(values).then(() => {
					frappe.show_alert({ message: __("Band, category and gross range set for {0}", [level]), indicator: "green" }, 4);
					fill_sub_bands(frm, level, rows);
				});
			});
	}

	// Sub Bands A to E of the level (PDF section 3): an empty table is filled; rows that differ
	// are replaced only after HR confirms
	function fill_sub_bands(frm, level, rows) {
		if (!rows.length) return;
		// rows with an amount are HR's data; a blank row (the new form's first row) is not
		const current = (frm.doc[TABLE] || []).filter((r) => flt(r.gross_amount));
		const same =
			current.length === rows.length &&
			rows.every((row, i) => current[i].sub_band === row.sub_band && flt(current[i].gross_amount) === flt(row.gross_amount));
		if (same) return;
		const apply = () => {
			frm.clear_table(TABLE);
			rows.forEach((row) => frm.add_child(TABLE, row));
			frm.refresh_field(TABLE);
			frm.dirty();
			paint(frm);
		};
		if (!current.length) return apply();
		const list = rows.map((row) => `${row.sub_band}: ${format_currency(row.gross_amount, frm.doc.currency)}`).join(", ");
		frappe.confirm(
			__("Replace the {0} Sub Band rows with the PDF amounts for {1}?<br><br>{2}", [current.length, level, list]),
			apply
		);
	}

	/* ------------------------------------------ typed level: create it */
	// Level box: type a level as L<n> (e.g. L11) and press Enter (or leave the box): it is
	// selected, or created with Band B<n> when new (setup/employee_grade.py create_level).
	// One server call; it replaces Frappe's link check for L<n> values. Other names, and
	// users who may not create levels, get Frappe's usual behaviour.
	const NEW_LEVEL = /^\s*l\s*\d+\s*$/i;

	function allow_typed_level(frm) {
		const control = frm.get_field("alt_level");
		if (!control?.$input || control.__altTyped || !frappe.model.can_create("Employee Level")) return;
		control.__altTyped = true;
		// Frappe writes the placeholder only when it builds the input (ControlData
		// set_input_attributes), so the input gets it here as well as the field
		const hint = __("Select or type a new level");
		control.df.placeholder = hint;
		control.$input.attr("placeholder", hint);
		// how to add one, under the box (too long for the placeholder)
		frm.set_df_property("alt_level", "description", __("New level: type it (e.g. L11) and press Enter. Its Band (B11) is set and created automatically."));

		const check = control.validate_link_and_fetch.bind(control);
		control.validate_link_and_fetch = (value) => {
			if (!value || !NEW_LEVEL.test(value)) return check(value);
			return frappe.xcall("alantech_erp.setup.employee_grade.create_level", { level: value }).then((level) => {
				if (!level?.enabled) return check(level?.name || value); // disabled: Frappe clears it
				if (level.created) {
					frappe.show_alert({ message: __("Employee Level {0} created with Band {1}", [level.name, level.band]), indicator: "green" }, 4);
				}
				// what fetch_from would do, without a second call
				frappe.model.set_value(frm.doctype, frm.docname, "alt_band", level.band);
				return level.name;
			});
		};

		// Enter on a typed L<n>: take it now. Capture phase on the wrapper runs before the
		// dropdown's own Enter, which would pick "Create a new Employee Level" (a dialog).
		control.$wrapper[0].addEventListener(
			"keydown",
			(e) => {
				if (e.key !== "Enter" || e.target !== control.$input[0]) return;
				const typed = control.$input.val();
				if (!NEW_LEVEL.test(typed)) return;
				e.preventDefault();
				e.stopPropagation();
				control.awesomplete?.close();
				control.set_value(typed.trim());
			},
			true
		);
	}

	/* ------------------------------------------------- name: the grade code */
	// A new grade is named by its Grade Code, Level-Band (setup/employee_grade.py before_insert),
	// as the saved grades are (L10-B10): no Name box; the Level is required instead.
	function name_from_level(frm) {
		// Frappe adds this box itself for Prompt naming (not a DocType field, so set_df_property
		// does not reach it): hidden on its control, on new and saved grades alike
		const name_box = frm.fields_dict.__newname;
		if (name_box) {
			name_box.df.reqd = 0;
			name_box.df.hidden = 1;
			name_box.refresh();
			name_box.$wrapper.addClass("hide-control").hide();
		}
		// Level (and its Band) is mandatory on every grade, saved ones too (ClickUp 14yr2e597h6)
		frm.toggle_reqd("alt_level", true);
		sync_name(frm);
	}

	// Frappe's save asks for __newname on a Prompt-named new record: kept equal to the Grade Code
	function sync_name(frm) {
		if (!frm.is_new()) return;
		const level = (frm.doc.alt_level || "").trim();
		const band = (frm.doc.alt_band || "").trim();
		// A space, not "": Frappe's save check lists "Name" (once per Sub Band row too) while
	// __newname is empty. The server strips it and names the grade Level-Band, or asks for a Level.
	frm.doc.__newname = level && band ? `${level}-${band}` : " ";
	}

	/* ---------------------------------------------------------------- paint */
	function paint(frm) {
		sync_name(frm);
		paint_grid(frm);
		paint_range(frm);
		$(frm.wrapper).find(".alt-gb-code b").text(grade_code(frm));
	}

	frappe.ui.form.on(DT, {
		setup(frm) {
			frm.set_query("sub_band", TABLE, () => ({ filters: { enabled: 1 } }));
			// one grade per category: only the categories no other grade has (and this grade's own)
			frm.set_query("alt_employee_category", () => ({
				query: "alantech_erp.setup.employee_grade.category_query",
				filters: { grade: frm.is_new() ? "" : frm.doc.name },
			}));
			frm.set_query("alt_level", () => ({ filters: { enabled: 1 } }));
			quick_delete(frm);
			// Frappe clears the page's secondary action when the form turns dirty
			// (toolbar.set_page_actions): Close back after it, it is most needed then
			$(frm.wrapper).on("dirty", () => setTimeout(() => add_close(frm)));
			$(frm.wrapper).addClass("alt-gb");
			$(frm.wrapper).on("grid-row-render", (e, grid_row) => {
				if (grid_row?.grid?.df?.fieldname !== TABLE) return;
				const s = stats(frm);
				paint_row(frm, grid_row, s ? s.high : 0);
			});
		},
		refresh(frm) {
			default_structure(frm);
			name_from_level(frm);
			allow_typed_level(frm);
			// after the branding app's own render (globalTabDesign.js renderSoon, 120 ms)
			paint(frm);
			setTimeout(() => paint(frm), 250);
			// instead of Frappe's "Filtered by: Grade equals ..." line (per document: Frappe copies the
			// field for each grade)
			frm.set_df_property(
				"alt_employee_category",
				"filter_description",
				__("A category marked Used is on another grade and cannot be picked: one category per grade.")
			);
			add_connections(frm);
			add_close(frm);
		},
		after_delete() {
			return frappe.set_route("List", DT);
		},
		alt_employee_category(frm) {
			// a category on another grade: refused at once, not on Save (ClickUp 14yr2e59611)
			const category = frm.doc.alt_employee_category;
			if (!category) return;
			frappe
				.call({
					method: "alantech_erp.setup.employee_grade.category_owner_of",
					args: { category, grade: frm.is_new() ? null : frm.doc.name },
				})
				.then((r) => {
					if (!r.message || frm.doc.alt_employee_category !== category) return;
					frm.set_value("alt_employee_category", "");
					frappe.msgprint({
						title: __("Category Already Used"),
						indicator: "red",
						message: __("Employee Category {0} already belongs to grade {1}. A category can be on one grade only.", [
							`<b>${esc(category)}</b>`,
							`<b>${esc(r.message)}</b>`,
						]),
					});
				});
		},
		alt_level(frm) {
			// Band follows the Level: fetched from the Employee Level (fetch_from); the server
			// sets it again on save. Cleared with the Level.
			if (!frm.doc.alt_level) frm.set_value("alt_band", "");
			fill_from_level(frm);
			paint(frm);
		},
		alt_band: paint,
		alt_min_gross: paint,
		alt_max_gross: paint,
		alt_sub_bands_add: paint,
		alt_sub_bands_remove: paint,
	});

	frappe.ui.form.on("Employee Grade Sub Band", {
		gross_amount: (frm) => paint(frm),
		sub_band(frm, cdt, cdn) {
			const row = locals[cdt][cdn];
			const other = row.sub_band && (frm.doc[TABLE] || []).find((r) => r.name !== row.name && r.sub_band === row.sub_band);
			if (other) {
				// duplicate Sub Band: refused at once, not on Save (ClickUp 14yr2e597h6)
				const value = row.sub_band;
				frappe.model.set_value(cdt, cdn, "sub_band", "");
				frappe.msgprint({
					title: __("Duplicate Sub Band"),
					indicator: "red",
					message: __("Sub Band {0} is already in row {1}. Keep one row per sub band.", [`<b>${esc(value)}</b>`, other.idx]),
				});
			}
			paint(frm);
		},
	});

	/* ---------------------------------------------------------------- style */
	if (!document.getElementById("alt-gb-style")) {
		const css = `
			/* Frappe's Connections links above the form: the small Connections button shows the
			   same doctypes with their counts (ClickUp 14yr2e59611) */
			.alt-gb .form-dashboard-section.form-links{display:none !important}
			.alt-gb .alt-gb-note{color:var(--text-light);font-size:12px;white-space:nowrap}
			.alt-gb .alt-gb-code{padding:3px 10px;border-radius:6px;background:var(--gray-100,#f1f5f9);
				color:var(--text-muted);font-size:12px;white-space:nowrap}
			.alt-gb .alt-gb-code b{color:var(--text-color);font-weight:600}
			/* one Add Row (ClickUp 14yr2e597h6): the green one at the section head; the table's own
			   (grid_row_views.js top button, drawer cards' "+ Add row") is hidden for Sub Bands */
			.alt-gb .frappe-control[data-fieldname="alt_sub_bands"] .alt-rv-add,
			.alt-gb .frappe-control[data-fieldname="alt_sub_bands"] .alt-tc__add{display:none !important}
			.alt-gb .alt-gb-addrow{display:inline-flex;align-items:center;gap:4px;border:1px solid #bbf7d0 !important;
				background:#f0fdf4 !important;color:#15803d !important;font-weight:600}
			.alt-gb .alt-gb-addrow svg{width:14px;height:14px}
			/* Maximum Gross: the sync link sits on the label's line, at the right */
			.alt-gb .frappe-control:has(> .form-group .alt-gb-sync) .form-group{display:flex;flex-wrap:wrap;align-items:baseline}
			.alt-gb .frappe-control:has(> .form-group .alt-gb-sync) .form-group > .clearfix{flex:1 1 auto}
			.alt-gb .frappe-control:has(> .form-group .alt-gb-sync) .form-group > :not(.clearfix, .alt-gb-sync){flex:1 1 100%}
			.alt-gb .alt-gb-sync{margin-left:auto;color:var(--green-600,#16a34a);font-size:12px;cursor:pointer}
			.alt-gb .alt-gb-sync:hover{text-decoration:underline}
			.alt-gb .alt-gb-warn .form-control{border-color:#f59e0b !important;background:#fffbeb !important}
			.alt-gb .alt-gb-alert{grid-column:1 / -1;display:flex;flex-direction:column;gap:8px;padding:12px 16px;
				border:1px solid #fde68a;border-radius:10px;background:#fffbeb;color:#92400e;font-size:13px}
			.alt-gb .alt-gb-alert__line{display:flex;align-items:center;gap:10px}
			.alt-gb .alt-gb-alert__line > svg{flex:none;color:#d97706}
			.alt-gb .alt-gb-alert__text{flex:1 1 auto}
			.alt-gb .alt-gb-alert__fix{flex:none;border:1px solid #f59e0b !important;background:#fff !important;
				color:#92400e !important;font-weight:600}
			/* Sub Bands: progression scale and footer summary */
			.alt-gb .alt-gb-scale{display:flex;align-items:center}
			.alt-gb .alt-gb-bar{width:100%;max-width:140px;height:6px;border-radius:999px;background:var(--gray-200,#e5e7eb);overflow:hidden}
			.alt-gb .alt-gb-bar > span{display:block;height:100%;border-radius:inherit;background:#10b981;transition:width .2s}
			.alt-gb .grid-heading-row .alt-gb-scale .static-area{font-weight:inherit}
			.alt-gb .alt-gb-summary{display:inline-block;margin-right:12px;color:var(--text-muted);font-size:12px;vertical-align:middle}
			.alt-gb .alt-gb-summary b{color:var(--text-color);font-weight:600}
			html[data-theme="dark"] .alt-gb .alt-gb-alert{background:rgba(245,158,11,.12);border-color:rgba(245,158,11,.4);color:#fcd34d}
			html[data-theme="dark"] .alt-gb .alt-gb-warn .form-control{background:rgba(245,158,11,.1) !important}
			html[data-theme="dark"] .alt-gb .alt-gb-alert__fix{background:transparent !important;color:#fcd34d !important}
			html[data-theme="dark"] .alt-gb .alt-gb-addrow{background:rgba(16,185,129,.12) !important;border-color:rgba(16,185,129,.4) !important;color:#6ee7b7 !important}
		`;
		$("<style id='alt-gb-style'>").text(css).appendTo(document.head);
	}
})();
