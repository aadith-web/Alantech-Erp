// Child tables on a form: a "Row #n Details" view, a reworked "Editing Row #n" editor and row actions.
// For every Table field of a form (not tables inside dialogs, not in_place_edit tables):
//   table    eye (view) + pencil (edit, only while the table is editable) on each row; a click on a row opens its details view
//            (no inline editing on click); "{n} items" + "+ Add Row" at the top (the bottom Add Row
//            is hidden; it adds the line in the table itself, see drawer_table_cards.js); "Click any row..." hint beside the table label; totals under the table
//            (Total Qty and Count when the row has a qty field, plus the child DocType's own totals)
//   view     read-only card: # chip, "Row #n Details — {main link}", status badge, Edit Row,
//            previous / next, close; the row's fields in 3 columns, links with ↗, long text full
//            width; a labelled section shown only on a condition (depends_on) is a highlighted panel
//            with its description as subtitle and its Check fields as chips in the panel header.
//            Ctrl+Up / Ctrl+Down: previous / next row, Esc: close
//   edit     Frappe's own row form (every field, event and fetch as before), with a # chip and the
//            status badge in the title, View Mode / previous / next / close at the right of the title, row actions below,
//            single-column sections laid out in 3 columns, the conditional panel as above, and
//            Close Preview (puts the row back as it was when opened) / Delete (Frappe's own, only on
//            phones still in the heading, where the footer is hidden) / Save & Close (closes; saves the
//            document if it is already saved and has changes) in the footer
// Per child DocType options (all optional), registered by its parent's form script:
//   (frappe.ui.form.alt_row_views ||= {})["Employee Asset Handover Item"] = {
//     badge: "condition",                         // Select field shown as the status badge
//     badge_colors: { Good: "green", Damaged: "red" },
//     sections: { damage_section: { icon: "shield", edit_hint: __("...") } },
//     totals: [{ label, value(rows, frm) -> number, fieldtype: "Currency", tone: "red" }],
//     row_delete: true,                           // trash icon on each row (editable table), deletes
//                                                 // that row after "Are you sure you want to delete
//                                                 // this row?" (also the drawer cards' delete)
//   };
// Styles: public/css/alantech_desk.css ("Grid row views").
(() => {
	if (window.__alt_row_views) return;
	window.__alt_row_views = true;

	const options = () => (frappe.ui.form.alt_row_views ||= {});
	const conf = (grid) => options()[grid?.df?.options] || {};
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const LONG = ["Small Text", "Text", "Long Text", "Text Editor", "Code", "Markdown Editor", "HTML Editor", "JSON"];
	const STATUS_NAMES = /^(status|condition|state)$/;
	const RED = /damag|reject|cancel|lost|fail|overdue|expired|block|closed/i;
	const GREEN = /good|active|approv|complet|paid|success|open|ok|new/i;
	const AMBER = /pend|draft|hold|partial|wait|repair/i;

	// lucide paths (stroke icons, 24 x 24)
	const PATHS = {
		eye: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
		pencil: '<path d="M21.17 6.81a1 1 0 0 0-3.98-3.99L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5z"/><path d="m15 5 4 4"/>',
		x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
		left: '<path d="m15 18-6-6 6-6"/>',
		right: '<path d="m9 18 6-6-6-6"/>',
		out: '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
		keyboard: '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="M6 8h.01M10 8h.01M14 8h.01M18 8h.01M8 12h.01M12 12h.01M16 12h.01M7 16h10"/>',
		shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
		alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
		checked: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="m9 12 2 2 4-4"/>',
		unchecked: '<rect width="18" height="18" x="3" y="3" rx="2"/>',
		plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
		check: '<path d="M20 6 9 17l-5-5"/>',
		trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/>',
	};
	const icon = (name, size = 16) =>
		`<svg class="alt-rv-ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[name] || ""}</svg>`;

	// a form's own table, not one in a dialog, a web form or an in-place-edit field
	function applies(grid) {
		if (!grid || !grid.frm || !grid.df || grid.df.in_place_edit) return false;
		const el = grid.wrapper && grid.wrapper[0];
		return !el || !el.closest(".modal");
	}

	function visible(df, doc, frm) {
		if (!df || df.hidden) return false;
		const expr = df.depends_on;
		if (!expr) return true;
		try {
			if (expr.startsWith("eval:")) return !!frappe.utils.eval(expr.slice(5), { doc, parent: frm ? frm.doc : {} });
			return !!doc[expr];
		} catch (e) {
			return true;
		}
	}

	const fields_of = (row) => row.docfields || row.grid.docfields || frappe.meta.get_docfields(row.grid.df.options);

	function badge_field(row) {
		const name = conf(row.grid).badge;
		const fields = fields_of(row);
		return name
			? fields.find((df) => df.fieldname === name)
			: fields.find((df) => df.fieldtype === "Select" && STATUS_NAMES.test(df.fieldname));
	}

	function tone(grid, value) {
		const own = (conf(grid).badge_colors || {})[value];
		if (own) return own;
		if (RED.test(value)) return "red";
		if (AMBER.test(value)) return "amber";
		if (GREEN.test(value)) return "green";
		return "gray";
	}

	function badge_html(grid, value) {
		if (!value) return "";
		return `<span class="alt-rv-badge" data-tone="${tone(grid, value)}"><i></i>${esc(__(value))}</span>`;
	}

	const main_link = (row) => {
		const fields = fields_of(row);
		return fields.find((df) => df.fieldtype === "Link" && df.reqd) || fields.find((df) => df.fieldtype === "Link" && df.in_list_view);
	};

	/* ------------------------------------------------------------------------------- view modal */

	let view = null; // { row, el }

	function link_html(df, doc, value, chip) {
		const doctype = df.fieldtype === "Dynamic Link" ? doc[df.options] : df.options;
		if (!doctype) return esc(value);
		const href = frappe.utils.get_form_link(doctype, value);
		return `<a class="alt-rv-link${chip ? " is-chip" : ""}" href="${esc(href)}" target="_blank" rel="noopener">${esc(value)}${icon("out", 12)}</a>`;
	}

	function value_html(row, df, title_df) {
		const doc = row.doc;
		const value = doc[df.fieldname];
		const empty = value === undefined || value === null || value === "";
		if (df.fieldtype === "Check") return cint(value) ? __("Yes") : __("No");
		if (empty) return `<span class="alt-rv-empty">—</span>`;
		if (["Link", "Dynamic Link"].includes(df.fieldtype)) return link_html(df, doc, value, df === title_df);
		if (df.fieldtype === "Select" && df === badge_field(row)) return badge_html(row.grid, value);
		if (["Data", "Read Only", "Select", "Small Text", "Text", "Long Text", "Code", "JSON"].includes(df.fieldtype)) {
			return esc(__(value));
		}
		return frappe.format(value, df, { inline: true, only_value: true }, doc);
	}

	function sections_of(row) {
		const frm = row.frm;
		const out = [{ df: null, fields: [] }];
		for (const df of fields_of(row)) {
			if (["Section Break", "Tab Break"].includes(df.fieldtype)) {
				out.push({ df, fields: [] });
				continue;
			}
			if (frappe.model.no_value_type.includes(df.fieldtype)) continue;
			if (!visible(df, row.doc, frm)) continue;
			out[out.length - 1].fields.push(df);
		}
		return out.filter((s) => s.fields.length && (!s.df || visible(s.df, row.doc, frm)));
	}

	// a labelled section shown only on a condition: the highlighted panel
	const is_panel = (df) => !!(df && df.label && df.depends_on);

	function view_body(row) {
		const title_df = main_link(row);
		return sections_of(row)
			.map(({ df, fields }) => {
				const panel = is_panel(df);
				const sconf = (df && (conf(row.grid).sections || {})[df.fieldname]) || {};
				// a panel's Check fields go to its header as chips
				const chips = panel ? fields.filter((f) => f.fieldtype === "Check") : [];
				const cells = fields
					.filter((f) => !chips.includes(f))
					.map((f) => {
						const long = LONG.includes(f.fieldtype);
						const val = value_html(row, f, title_df);
						return `<div class="alt-rv-cell${long ? " is-long" : ""}">
							<div class="alt-rv-label${f.reqd ? " reqd" : ""}">${esc(__(f.label || f.fieldname))}</div>
							<div class="alt-rv-value${long ? " is-text" : ""}">${val}</div>
						</div>`;
					})
					.join("");
				let head = "";
				if (df && df.label) {
					const chip_html = chips
						.map((f) => {
							const on = cint(row.doc[f.fieldname]);
							return `<span class="alt-rv-chip${on ? " is-on" : ""}">${icon(on ? "checked" : "unchecked", 14)}${
								on ? __("Yes") : __("No")
							} — ${esc(__(f.label))}</span>`;
						})
						.join("");
					head = `<div class="alt-rv-sec-head">
						${panel ? `<span class="alt-rv-sec-icon">${icon(sconf.icon || "shield", 16)}</span>` : ""}
						<div class="alt-rv-sec-title">
							<div>${esc(__(df.label))}</div>
							${df.description ? `<small>${esc(__(df.description))}</small>` : ""}
						</div>
						${chip_html ? `<div class="alt-rv-sec-chips">${chip_html}</div>` : ""}
					</div>`;
				}
				return `<section class="alt-rv-section${panel ? " is-panel" : ""}">${head}<div class="alt-rv-grid">${cells}</div></section>`;
			})
			.join("");
	}

	function shortcuts_html() {
		return `<div class="alt-rv-shortcuts">
			${icon("keyboard", 15)}<span>${__("Shortcuts")}:</span>
			<kbd>${__("Ctrl + Up")}</kbd><span class="alt-rv-muted">${__("Previous Row")}</span><b>•</b>
			<kbd>${__("Ctrl + Down")}</kbd><span class="alt-rv-muted">${__("Next Row")}</span><b>•</b>
			<kbd>${__("ESC")}</kbd><span class="alt-rv-muted">${__("Close")}</span>
		</div>`;
	}

	function render_view() {
		const { row, el } = view;
		row.sync_doc_from_locals && row.sync_doc_from_locals();
		const doc = row.doc;
		const title_df = main_link(row);
		const title = title_df && doc[title_df.fieldname];
		const bdf = badge_field(row);
		const editable = row.grid.is_editable();
		el.querySelector(".alt-rv-modal").innerHTML = `
			<div class="alt-rv-head">
				<span class="alt-rv-idx">#${doc.idx}</span>
				<div class="alt-rv-title">${__("Row #{0} Details", [doc.idx])}${title ? ` — ${esc(title)}` : ""}</div>
				${bdf ? badge_html(row.grid, doc[bdf.fieldname]) : ""}
				<div class="alt-rv-head-actions">
					${editable ? `<button type="button" class="btn alt-rv-btn is-dark" data-act="edit">${icon("pencil", 14)}${__("Edit Row")}</button>` : ""}
					<div class="alt-rv-nav">
						<button type="button" class="btn alt-rv-btn is-icon" data-act="prev" title="${__("Previous Row")}" ${row.has_prev() ? "" : "disabled"}>${icon("left")}</button>
						<button type="button" class="btn alt-rv-btn is-icon" data-act="next" title="${__("Next Row")}" ${row.has_next() ? "" : "disabled"}>${icon("right")}</button>
					</div>
					<button type="button" class="btn alt-rv-btn is-icon" data-act="close" title="${__("Close")}">${icon("x")}</button>
				</div>
			</div>
			<div class="alt-rv-body">${view_body(row)}</div>
			<div class="alt-rv-foot">
				${shortcuts_html()}
				<button type="button" class="btn alt-rv-btn" data-act="close">${__("Close")}</button>
			</div>`;
	}

	function open_view(row) {
		if (!row || !row.doc) return;
		const open_form = frappe.ui.form.get_open_grid_form();
		if (open_form) open_form.hide_form();
		if (!view) {
			const el = document.createElement("div");
			el.className = "alt-rv-backdrop";
			el.innerHTML = `<div class="alt-rv-modal" role="dialog" aria-modal="true"></div>`;
			el.addEventListener("mousedown", (e) => {
				if (e.target === el) close_view();
			});
			el.addEventListener("click", (e) => {
				const btn = e.target.closest("[data-act]");
				if (!btn || !view) return;
				const act = btn.dataset.act;
				if (act === "close") close_view();
				else if (act === "prev") step_view(-1);
				else if (act === "next") step_view(1);
				else if (act === "edit") {
					const r = view.row;
					close_view();
					r.toggle_view(true);
				}
			});
			document.body.appendChild(el);
			document.addEventListener("keydown", view_keys, true);
			document.body.classList.add("alt-rv-open");
			view = { row, el };
		}
		view.row = row;
		render_view();
	}

	function close_view() {
		if (!view) return;
		view.el.remove();
		view = null;
		document.removeEventListener("keydown", view_keys, true);
		document.body.classList.remove("alt-rv-open");
	}

	function row_at(grid, index) {
		if (!grid.data[index]) return null;
		const any = grid.grid_rows[0];
		any && any.change_page_if_reqd && any.change_page_if_reqd(index);
		return grid.grid_rows[index] || null;
	}

	function step_view(delta) {
		const row = view && row_at(view.row.grid, view.row.doc.idx - 1 + delta);
		if (row) open_view(row);
	}

	function view_keys(e) {
		if (!view) return;
		if (e.key === "Escape") {
			e.preventDefault();
			e.stopImmediatePropagation();
			close_view();
		} else if ((e.ctrlKey || e.metaKey) && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
			e.preventDefault();
			e.stopImmediatePropagation();
			step_view(e.key === "ArrowUp" ? -1 : 1);
		}
	}

	// leaving the form closes the view
	$(document).on("page-change", () => view && close_view());

	/* ---------------------------------------------------------------------------- edit modal */

	const RESTORABLE = (df) => !frappe.model.no_value_type.includes(df.fieldtype) && !df.read_only;

	function decorate_edit(row) {
		const form = row.grid_form;
		if (!form || !form.wrapper) return;
		const $w = form.wrapper;
		$w.addClass("alt-rv-edit");

		if (!form.__alt_rv) {
			form.__alt_rv = true;
			const $title = $w.find(".grid-header-toolbar .panel-title");
			$title.before(`<span class="alt-rv-idx"></span>`);
			$title.after(`<span class="alt-rv-edit-badge"></span>`);
			$w.find(".grid-header-toolbar").append(`<div class="alt-rv-edit-actions">
				<button type="button" class="btn alt-rv-btn is-mint" data-act="view">${icon("eye", 14)}${__("View Mode")}</button>
				<div class="alt-rv-nav">
					<button type="button" class="btn alt-rv-btn is-icon" data-act="prev" title="${__("Previous Row")}">${icon("left")}</button>
					<button type="button" class="btn alt-rv-btn is-icon" data-act="next" title="${__("Next Row")}">${icon("right")}</button>
				</div>
				<button type="button" class="btn alt-rv-btn is-icon" data-act="close" title="${__("Close")}">${icon("x")}</button>
			</div>`);
			const $shortcuts = $w.find(".grid-footer-toolbar .grid-shortcuts");
			$shortcuts.replaceWith(shortcuts_html());
			$w.find(".grid-footer-toolbar").append(`<div class="alt-rv-foot-actions">
				<button type="button" class="btn alt-rv-btn" data-act="cancel">${__("Close Preview")}</button>
				<button type="button" class="btn alt-rv-btn is-danger" data-act="delete">${__("Delete")}</button>
				<button type="button" class="btn btn-primary alt-rv-btn" data-act="save">${icon("check", 14)}${__("Save & Close")}</button>
			</div>`);
			// core closes the row on any click in the heading / footer: handled (and stopped) on our
			// own button groups, which sit inside them
			$w.find(".alt-rv-edit-actions, .alt-rv-foot-actions").on("click", "[data-act]", function () {
				const r = form.row;
				const act = this.dataset.act;
				if (act === "view") {
					r.hide_form();
					open_view(r);
				} else if (act === "prev" && r.has_prev()) r.toggle_view(false, () => r.open_prev());
				else if (act === "next" && r.has_next()) r.toggle_view(false, () => r.open_next());
				else if (act === "close") r.toggle_view(false);
				else if (act === "cancel") cancel_edit(r);
				else if (act === "delete") $w.find(".grid-delete-row").trigger("click");
				else if (act === "save") save_edit(r);
				return false;
			});
		}

		const doc = row.doc;
		$w.find(".alt-rv-idx").text(`#${doc.idx}`);
		$w.find('[data-act="prev"]').prop("disabled", !row.has_prev());
		$w.find('[data-act="next"]').prop("disabled", !row.has_next());
		$w.find(".alt-rv-foot-actions").toggle(row.grid.is_editable());
		refresh_edit_badge(row);
		decorate_edit_sections(row);

		// Frappe hides its Delete where the table's rows may not be deleted
		const core_delete = $w.find(".grid-delete-row")[0];
		$w.find('[data-act="delete"]').toggle(!!core_delete && core_delete.style.display !== "none" && !core_delete.classList.contains("hidden"));

		// what Close Preview puts back
		row.__alt_rv_snapshot = {};
		fields_of(row)
			.filter(RESTORABLE)
			.forEach((df) => (row.__alt_rv_snapshot[df.fieldname] = doc[df.fieldname]));
	}

	function refresh_edit_badge(row) {
		const form = row.grid_form;
		if (!form || !form.wrapper) return;
		const bdf = badge_field(row);
		form.wrapper.find(".alt-rv-edit-badge").html(bdf ? badge_html(row.grid, row.doc[bdf.fieldname]) : "");
	}

	function decorate_edit_sections(row) {
		const layout = row.grid_form && row.grid_form.layout;
		if (!layout || !layout.sections) return;
		const sconfs = conf(row.grid).sections || {};
		layout.sections.forEach((section) => {
			const df = section.df;
			const $s = $(section.wrapper);
			// one column of fields: 3 per line (CSS)
			$s.toggleClass("alt-rv-cols", $s.find("> .section-body > .form-column").length === 1);
			if (!is_panel(df) || $s.hasClass("alt-rv-panel")) return;
			const sconf = sconfs[df.fieldname] || {};
			$s.addClass("alt-rv-panel");
			const $head = $s.find("> .section-head");
			$head.prepend(`<span class="alt-rv-sec-icon">${icon(sconf.edit_icon || "alert", 16)}</span>`);
			if (sconf.edit_hint) $head.append(`<span class="alt-rv-sec-hint">${esc(sconf.edit_hint)}</span>`);
		});
	}

	function cancel_edit(row) {
		const before = row.__alt_rv_snapshot || {};
		const doc = row.doc;
		const changed = Object.keys(before).filter((f) => (doc[f] ?? "") !== (before[f] ?? ""));
		row.toggle_view(false);
		// one by one, so each field's own events (fetches, totals) run as when it was typed
		changed.reduce(
			(p, f) => p.then(() => frappe.model.set_value(doc.doctype, doc.name, f, before[f])),
			Promise.resolve()
		);
	}

	function save_edit(row) {
		const frm = row.frm;
		row.toggle_view(false);
		// a new document is saved with the form's own Save (in the drawer, saving it moves to the page)
		if (frm && !frm.is_new() && frm.is_dirty() && frm.doc.docstatus === 0) frm.save();
	}

	/* --------------------------------------------------------------------------------- table */

	function decorate_grid(grid) {
		if (!applies(grid) || !grid.wrapper) return;
		const $grid = grid.form_grid || grid.wrapper.find(".form-grid");
		$grid.addClass("alt-rv");
		grid.wrapper.addClass("alt-rv-table");

		// hint beside the table's label
		const $label = grid.wrapper.children(".control-label").first(); // grid.wrapper is the .grid-field
		if ($label.length && !grid.wrapper.find(".alt-rv-hint").length) {
			$label.wrap(`<div class="alt-rv-label-row"></div>`);
			$label.after(`<span class="alt-rv-hint">${__("Click any row for Details View or use action icons")}</span>`);
		}

		// label line: "Assets  {n} items ........ hint  + Add Row"
		const can_add = grid.is_editable() && !grid.cannot_add_rows && !grid.df.cannot_add_rows;
		let $top = grid.__alt_rv_top;
		if (!$top) {
			$top = grid.__alt_rv_top = $(`<div class="alt-rv-top">
				<span class="alt-rv-count"></span>
				<button type="button" class="btn alt-rv-btn alt-rv-add">${icon("plus", 14)}${__("Add Row")}</button>
			</div>`);
			$top.on("click", ".alt-rv-add", (e) => {
				e.stopPropagation();
				// a new line to fill in the table itself, as in the new-record form (drawer_table_cards.js)
				if (frappe.ui.form.alt_add_in_table?.(grid)) return false;
				const doc = grid.add_new_row(null, null, false, null, true);
				const row = doc && grid.grid_rows_by_docname && grid.grid_rows_by_docname[doc.name];
				if (row) row.toggle_view(true);
				return false;
			});
			const $row = grid.wrapper.find(".alt-rv-label-row");
			$row.find(".control-label").after($top.find(".alt-rv-count"));
			$row.append($top);
		}
		const n = (grid.data || []).length;
		grid.wrapper.find(".alt-rv-count").text(n === 1 ? __("1 item") : __("{0} items", [n]));
		$top.find(".alt-rv-add")[0].style.display = can_add ? "" : "none"; // not toggle(): it asks for the page's styles
		$grid.closest(".frappe-control").toggleClass("alt-rv-top-add", can_add);
		// read-only table (submitted doc, read-only field, disabled form): no pencil, the eye stays
		$grid.toggleClass("alt-rv-readonly", !grid.is_editable());

		render_totals(grid);
	}

	function render_totals(grid) {
		if (!applies(grid) || !grid.wrapper) return;
		const fields = grid.docfields || [];
		const rows = (grid.frm && grid.frm.doc[grid.df.fieldname]) || [];
		const items = [];
		const qty = fields.find((df) => /^(qty|quantity)$/.test(df.fieldname) && ["Int", "Float"].includes(df.fieldtype));
		if (qty && !frappe.ui.form.alt_item_count?.(grid)) {
			const sum = rows.reduce((s, r) => s + flt(r[qty.fieldname]), 0);
			const decimals = Math.min(3, (String(flt(sum, 3)).split(".")[1] || "").length);
			items.push(`<span>${__("Total Qty")} - <b>${format_number(sum, null, decimals)}</b></span>`, `<span>${__("Line Items")} - <b>${rows.length}</b></span>`);
		}
		(conf(grid).totals || []).forEach((t) => {
			let v = 0;
			try {
				v = t.value(rows, grid.frm);
			} catch (e) {
				console.error("Grid total", e);
			}
			const shown = t.fieldtype === "Currency"
				? format_currency(v, (grid.frm && grid.frm.doc.currency) || frappe.defaults.get_default("currency"))
				: format_number(v);
			items.push(`<span>${esc(t.label)}: <b${t.tone ? ` data-tone="${t.tone}"` : ""}>${shown}</b></span>`);
		});
		let $t = grid.wrapper.find(".alt-rv-totals");
		if (!items.length) return $t.remove();
		if (!$t.length) $t = $(`<div class="alt-rv-totals"></div>`).insertAfter(grid.wrapper.find(".form-grid-container").first());
		$t.html(items.join(""));
	}

	const pending = new Set();
	function schedule(grid) {
		if (pending.has(grid)) return;
		pending.add(grid);
		requestAnimationFrame(() => {
			pending.delete(grid);
			decorate_grid(grid);
		});
	}

	// a click on a row opens its details view (before core's handlers make the cell editable)
	document.addEventListener(
		"click",
		(e) => {
			const t = e.target;
			if (!(t instanceof Element)) return;
			const data_row = t.closest(".form-grid.alt-rv .grid-body .grid-row > .data-row");
			if (!data_row || data_row.classList.contains("editable-row")) return;
			if (t.closest(".row-check, .grid-row-check, .row-index, .col:last-child, .field-area, a, input, select, textarea, button")) return;
			const row = $(data_row).closest(".grid-row").data("grid_row");
			if (!row || !row.doc || !applies(row.grid)) return;
			e.stopPropagation();
			e.preventDefault();
			open_view(row);
		},
		true
	);

	// option row_delete: delete one row after a confirmation
	function confirm_delete_row(row) {
		const grid = row && row.grid;
		if (!grid || !grid.is_editable() || grid.cannot_delete_rows || grid.df.cannot_delete_rows) return;
		frappe.confirm(__("Are you sure you want to delete this row?"), () => {
			const live = grid.grid_rows_by_docname && grid.grid_rows_by_docname[row.doc.name];
			(live || row).remove();
		});
	}

	/* --------------------------------------------------------------------------- core hooks */

	function patch_row(proto) {
		if (!proto || proto.__alt_rv) return;
		proto.__alt_rv = true;

		const show_form = proto.show_form;
		proto.show_form = function (...args) {
			if (view) close_view();
			const out = show_form.apply(this, args);
			try {
				if (applies(this.grid)) decorate_edit(this);
			} catch (e) {
				console.error("Grid row editor", e);
			}
			return out;
		};

		const add_open = proto.add_open_form_button;
		proto.add_open_form_button = function (...args) {
			const out = add_open.apply(this, args);
			try {
				const $btn = this.open_form_button;
				if (this.doc && $btn && $btn.hasClass && $btn.hasClass("btn-open-row") && applies(this.grid) && !$btn.find(".alt-rv-eye").length) {
					$btn.addClass("alt-rv-actions");
					$btn.find("a").first().addClass("alt-rv-pencil").html(icon("pencil", 15));
					$(`<a class="alt-rv-eye" title="${__("View")}">${icon("eye", 16)}</a>`)
						.prependTo($btn)
						.on("click", (e) => {
							e.stopPropagation();
							open_view(this);
							return false;
						});
					if (conf(this.grid).row_delete) {
						$(`<a class="alt-rv-trash" title="${__("Delete Row")}">${icon("trash", 15)}</a>`)
							.appendTo($btn)
							.on("click", (e) => {
								e.stopPropagation();
								confirm_delete_row(this);
								return false;
							});
					}
				}
			} catch (e) {
				console.error("Grid row actions", e);
			}
			return out;
		};

		const format = proto._format_static_value;
		if (format) {
			proto._format_static_value = function (value, df, doc) {
				if (doc && value && df && df.fieldtype === "Select" && applies(this.grid) && badge_field(this) === df) {
					return badge_html(this.grid, value);
				}
				return format.call(this, value, df, doc);
			};
		}

		const refresh_field = proto.refresh_field;
		proto.refresh_field = function (...args) {
			const out = refresh_field.apply(this, args);
			if (this.doc && applies(this.grid)) {
				schedule(this.grid);
				if (this.grid_form && this.wrapper.hasClass("grid-row-open")) refresh_edit_badge(this);
			}
			return out;
		};
	}

	function patch_grid(proto) {
		if (!proto || proto.__alt_rv) return;
		proto.__alt_rv = true;
		// the header row is the first GridRow made: patch before the data rows are drawn
		const make_head = proto.make_head;
		proto.make_head = function (...args) {
			const out = make_head.apply(this, args);
			if (this.header_row) patch_row(Object.getPrototypeOf(this.header_row));
			return out;
		};
		const refresh = proto.refresh;
		proto.refresh = function (...args) {
			const out = refresh.apply(this, args);
			try {
				if (applies(this)) schedule(this);
			} catch (e) {
				console.error("Grid row views", e);
			}
			return out;
		};
	}

	const Table = frappe.ui.form.ControlTable;
	if (Table && !Table.prototype.__alt_rv) {
		Table.prototype.__alt_rv = true;
		const make = Table.prototype.make;
		Table.prototype.make = function (...args) {
			const out = make.apply(this, args);
			if (this.grid) patch_grid(Object.getPrototypeOf(this.grid));
			return out;
		};
	}

	frappe.ui.form.alt_open_row_view = open_view;
	frappe.ui.form.alt_confirm_delete_row = confirm_delete_row;
})();
