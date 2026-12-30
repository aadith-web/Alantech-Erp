// Child tables in the new-record drawer (form_drawer.js), drawn like the table of the Edit / View page.
// Every Table field of a form shown in the drawer gets, in place of Frappe's grid:
//   toolbar   the table's label and "{n} items", the table's picker ("+ Add Asset", see PICKERS below;
//             else Frappe's Add Multiple when the grid has it), the Button fields of the table's section
//             (e.g. Get Assets Held by Employee, moved here from above the table), Clear all
//   header    No. · one column per field ticked In List View on the child DocType (Customize Form), in
//             the DocType's order. Shown for an empty table too, over a "No assets added yet" box
//   row       read-only values as text, editable fields as real Frappe controls that are flat until the
//             row is hovered or focused (numbers with − / +). Rich text and code show as one line of
//             text; a click opens the row's fields on it. A field whose depends_on does not hold for the
//             row leaves its cell empty.
//             Edit (pencil) opens every field of the row under it, in the DocType's order under its
//             section headings; the same button closes them again. A red dot on the pencil: a required
//             field that has no input in the row itself is still empty.
//             Delete: after a confirmation when the child DocType has grid_row_views.js' row_delete
//             option. depends_on, mandatory_depends_on and read_only_depends_on are followed
//             (doc = row, parent = the form).
//   footer    Line Items, the total of the quantity column, "+ Pick more assets" (picker) or "+ Add row"
// Rows: from 768px up the cards are compact rows of one table, the labels once above them (row_layout). Every
// column fits the panel's width: what does not is on a small line under the row (read-only details first), long
// text on its own line with its label as placeholder; the item description in the Product Name column, under it. The expanded row is a card as above;
// on a phone all of them are.
// Cards only: no switch back to Frappe's table inside the drawer.
// PICKERS: a form script registers how rows of a child DocType are picked, e.g.
//   (frappe.ui.form.alt_table_pickers ||= {})["Employee Asset Handover Item"] = {
//     label, more_label, total_label, empty(frm) -> html, pick(frm, grid),
//     hide_line_items, hide_more (leave these out of the footer) }
// The grid stays the real one underneath (hidden): add / remove go through it, so every form script
// (row add / remove events, totals, fetches) runs as before. Values are set with frappe.model, the
// way the grid's own row form does. Outside the drawer (after Save: the full page) the grid shows.
// Styles: public/css/alantech_desk.css ("Drawer table cards").
(() => {
	if (window.__alt_drawer_cards) return;
	window.__alt_drawer_cards = true;

	const pickers = () => (frappe.ui.form.alt_table_pickers ||= {});
	const picker_of = (grid) => pickers()[grid.df.options];
	const NUMERIC = ["Int", "Float", "Currency", "Percent"];
	const LONG = ["Small Text", "Text", "Long Text", "Text Editor", "Code"];
	// too tall for a table row: shown as text there, edited in the opened row
	const BLOCK = ["Text Editor", "HTML Editor", "Markdown Editor", "Code", "JSON", "Signature", "Geolocation", "Barcode"];
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));

	const in_drawer = (frm) =>
		!!frm?.page?.wrapper && document.body.classList.contains("alt-drawer-open") &&
		!!$(frm.page.wrapper).closest(".page-container.alt-drawer").length;

	// depends_on, mandatory_depends_on, read_only_depends_on of a row's field; a broken one gives `fallback`
	function holds(expr, row, frm, fallback) {
		try {
			if (typeof expr === "boolean") return expr;
			if (typeof expr === "function") return !!expr(row);
			if (expr.startsWith("eval:")) return !!frappe.utils.eval(expr.slice(5), { doc: row, parent: frm.doc });
			const value = row[expr];
			return Array.isArray(value) ? !!value.length : !!value;
		} catch (e) {
			return fallback;
		}
	}
	const visible = (df, row, frm) => !df.hidden && (!df.depends_on || holds(df.depends_on, row, frm, true));
	const required = (df, row, frm) =>
		df.mandatory_depends_on ? holds(df.mandatory_depends_on, row, frm, false) : !!df.reqd;
	const read_only = (df, row, grid) =>
		!editable(grid) ||
		!!df.is_virtual ||
		df.fieldtype === "Read Only" ||
		!grid.frm.get_perm(df.permlevel || 0, "write") ||
		(df.read_only_depends_on ? holds(df.read_only_depends_on, row, grid.frm, false) : !!df.read_only);

	// In List View as set in Customize Form. The row's own docfields are copies, where Frappe also ticks
	// the columns a user picked for the table (grid settings), so the DocType's fields are read instead.
	const in_list = (df, grid) => !!cint(frappe.meta.docfield_map[grid.df.options]?.[df.fieldname]?.in_list_view);

	// Which fields go where. Worked out on every draw from the row's docfields, so properties changed by
	// a form script (hidden, read_only, options...) are followed.
	//   listed:    the table's columns, In List View fields only
	//   main_link: the row's main Link (e.g. the Asset)
	//   all:       every field of the row, each with the Section / Tab Break it is under
	function plan(grid, row) {
		const { frm } = grid;
		const docfields =
			grid.grid_rows_by_docname?.[row?.name]?.docfields || grid.docfields || frappe.meta.get_docfields(grid.df.options);
		const all = [];
		let section = null;
		for (const df of docfields) {
			if (["Section Break", "Tab Break"].includes(df.fieldtype)) section = df;
			else if (
				(df.fieldtype === "Button" || !frappe.model.no_value_type.includes(df.fieldtype)) &&
				!df.hidden &&
				frm.get_perm(df.permlevel || 0, "read")
			) all.push({ df, section });
		}
		// and the text boxes a script asks for (zoho_items.js: the item description)
		const text = frappe.ui.form.alt_card_text?.[grid.df.options] || [];
		const listed = all.map(({ df }) => df).filter((df) => in_list(df, grid) || text.includes(df.fieldname));
		const main_link = listed.find((df) => df.fieldtype === "Link" && df.reqd) || listed.find((df) => df.fieldtype === "Link");
		const title = listed.find((df) => df.read_only && ["Data", "Read Only"].includes(df.fieldtype) && /(_name|title)$/.test(df.fieldname));
		const meta = [], cells = [];
		for (const df of listed) {
			if (df === title) continue;
			// the main Link is the chip beside the title once it is set
			if (df === main_link && title && row[title.fieldname] && row[df.fieldname]) continue;
			if (df.read_only && !df.read_only_depends_on && META_TYPES.includes(df.fieldtype)) meta.push(df);
			else cells.push(df);
		}
		return { all, listed, main_link, title, meta, cells };
	}

	/* ---- rows: one line per row, one header line */
	const wide_screen = window.matchMedia("(min-width: 768px)");
	const WIDTH = { Int: 56, Float: 56, Percent: 56, Check: 44, Currency: 80, Date: 100, Datetime: 130, Time: 80, Select: 90, Data: 90, "Read Only": 90 };
	// a quantity to type has its − / + in the row too
	const is_qty = (df) => ["Int", "Float"].includes(df.fieldtype) && !df.read_only && /qty|quantity/.test(df.fieldname);
	const width_of = (df) => (is_qty(df) ? 104 : WIDTH[df.fieldtype] || 105);
	const EDITORS = ["Text Editor", "Code", "HTML Editor", "Markdown Editor"];
	const LEAD_WIDTH = 150;
	const TEXT_WIDTH = 200; // with the description under it

	// {lead, cols: [df], lines: [df], facts: [df], text: [fieldname], main: the column the text is under,
	// width(df)} for all rows of the table; null: draw cards
	function row_layout(grid, rows, $host) {
		if (!wide_screen.matches || !rows.length) return null;
		const { frm } = grid;
		const plans = rows.map((row) => plan(grid, row));
		const { title, main_link } = plans[0];
		// "Item Name (ITEM-001)" is one column, headed as the Link
		const lead = title && rows.some((row) => row[title.fieldname]) ? main_link || title : null;
		const text = frappe.ui.form.alt_card_text?.[grid.df.options] || [];
		const cols = [], lines = [], facts = [];
		for (const df of plans[0].listed) {
			if (df === title || df === lead) continue;
			if (!rows.some((row, i) => visible(plans[i].listed.find((d) => d.fieldname === df.fieldname) || df, row, frm))) continue;
			(text.includes(df.fieldname) || EDITORS.includes(df.fieldtype) ? lines : cols).push(df);
		}
		const room = ($host[0].clientWidth || 700) - 96;
		const lead_width = lines.some((df) => text.includes(df.fieldname)) ? TEXT_WIDTH : LEAD_WIDTH;
		const width = (df) => (df === main_link && lead_width === TEXT_WIDTH ? TEXT_WIDTH : width_of(df));
		const need = () => cols.reduce((sum, df) => sum + width(df) + 6, lead ? lead_width + 6 : 0);
		const take_out = (test, to) => {
			for (let i = cols.length - 1; i >= 0 && need() > room; i--) if (test(cols[i])) to.unshift(...cols.splice(i, 1));
		};
		take_out((df) => df.read_only && META_TYPES.includes(df.fieldtype), facts);
		take_out((df) => LONG.includes(df.fieldtype), lines);
		const main = lead ? 0 : Math.max(0, cols.indexOf(main_link));
		return { lead, lead_width, width, cols, lines, facts, text, main };
	}

	function render_head(grid, $host, rows, layout) {
		$host.toggleClass("alt-tc-rows", !!layout);
		const $h = $host.find(".alt-tc__cols");
		if (!layout) return $h.empty();
		const { lead, lead_width, width, cols } = layout;
		const tracks = [...(lead ? [lead_width] : []), ...cols.map(width)].map((w) => `minmax(0, ${w}fr)`);
		$host[0].style.setProperty("--alt-tc-tracks", tracks.join(" "));
		const head = (df) => {
			const star = rows.some((row) => !read_only(df, row, grid) && required(df, row, grid.frm));
			const label = esc(__(df.label)).trim();
			return `<span class="${is_qty(df) ? "is-qty" : NUMERIC.includes(df.fieldtype) ? "is-num" : ""}" title="${label}">${label}${star ? '&nbsp;<i class="text-danger">*</i>' : ""}</span>`;
		};
		$h.html(`<span>#</span>${[...(lead ? [lead] : []), ...cols].map(head).join("")}`);
	}

	// The header's columns: a field listed for any row, in the DocType's order (a script may hide a field
	// on some rows only). The table's own docfields give the labels (e.g. "Amount (INR)").
	function columns(grid, plans) {
		const by_name = new Map();
		const reqd = new Set();
		plans.forEach((p) => p.listed.forEach((df) => {
			if (!by_name.has(df.fieldname)) by_name.set(df.fieldname, df);
			if (df.reqd) reqd.add(df.fieldname);
		}));
		const own = new Map((grid.docfields || []).map((df, i) => [df.fieldname, { df, i }]));
		const at = (name) => own.get(name)?.i ?? Infinity;
		return [...by_name.values()]
			.sort((a, b) => (at(a.fieldname) === at(b.fieldname) ? 0 : at(a.fieldname) - at(b.fieldname)))
			.map((df) => ({
				fieldname: df.fieldname,
				fieldtype: df.fieldtype,
				label: __(own.get(df.fieldname)?.df.label || df.label || ""),
				reqd: reqd.has(df.fieldname),
				size: size_of(df),
			}));
	}

	// edited in the opened row only, unless a script asks for it as a text box
	const is_block = (df, grid) =>
		BLOCK.includes(df.fieldtype) && !frappe.ui.form.alt_card_text?.[grid.df.options]?.includes(df.fieldname);

	// column width and alignment (CSS: .is-num, .is-step, .is-check, .is-text)
	const size_of = (df) =>
		["Int", "Float"].includes(df.fieldtype) ? "is-num is-step"
			: NUMERIC.includes(df.fieldtype) ? "is-num"
			: df.fieldtype === "Check" ? "is-check"
			: [...LONG, ...BLOCK, "Link", "Dynamic Link"].includes(df.fieldtype) ? "is-text" : "";

	// the quantity column totalled in the footer
	const qty_field = (grid) =>
		(grid.docfields || []).find((df) => !df.hidden && !df.read_only && NUMERIC.includes(df.fieldtype) && /^(qty|quantity)$/.test(df.fieldname));

	/* ---------------------------------------------------------------- rendering */

	function sync(grid) {
		const frm = grid.frm;
		const control = grid.wrapper && $(grid.wrapper).closest(".frappe-control")[0];
		if (!frm || !control) return;
		const on = in_drawer(frm);
		const host = control.querySelector(":scope > .alt-tc");
		control.classList.toggle("alt-tc-cards", on);
		if (!on) {
			host?.remove();
			grid.__alt_tc?.resize?.disconnect();
			control.classList.remove("alt-tc-on", "alt-tc-same-label");
			moved_buttons(grid).forEach((c) => c.$wrapper?.removeClass("alt-tc-moved"));
			return;
		}
		control.classList.add("alt-tc-on");
		// "Assets" section heading over an "Assets" table: the table's own label goes
		const head = $(control).closest(".form-section").find(".section-head").first().text().trim();
		const label = __(grid.df.label || "");
		control.classList.toggle("alt-tc-same-label", !!head && head.toLowerCase() === label.trim().toLowerCase());
		const first_row = (grid.grid_rows || [])[0];
		if (first_row) patch_row(Object.getPrototypeOf(first_row));
		const st = grid.__alt_tc || (grid.__alt_tc = { cards: new Map() });
		let $host = host ? $(host) : null;
		if (!$host) {
			$host = $(`<div class="alt-tc">
				<div class="alt-tc__bar"></div>
				<div class="alt-tc__cols" aria-hidden="true"></div>
				<div class="alt-tc__list"></div>
				<div class="alt-tc__foot"></div>
			</div>`).appendTo(control);
			st.cards = new Map();
			// an opened row's fields are as wide as the frame, however wide the table is
			const frame = $host.find(".alt-tc__frame")[0];
			st.resize?.disconnect();
			st.resize = new ResizeObserver(() => {
				frame.style.setProperty("--alt-tc-w", `${frame.clientWidth}px`);
				frame.classList.toggle("is-scroll", frame.scrollWidth > frame.clientWidth); // room above the scrollbar
			});
			st.resize.observe(frame);
			st.resize.observe(frame.querySelector(".alt-tc__thead")); // as wide as the columns
		}
		render_actions(grid, $host);
		render_cards(grid, $host, st);
		render_foot(grid, $host);
	}

	const editable = (grid) => grid.is_editable() && !grid.frm.doc.docstatus;
	const can_add = (grid) => editable(grid) && !(grid.cannot_add_rows || grid.df.cannot_add_rows);
	const can_delete = (grid) => editable(grid) && !(grid.cannot_delete_rows || grid.df.cannot_delete_rows);

	// Button fields in the table's section (e.g. Get Assets Held by Employee): shown in the toolbar
	function moved_buttons(grid) {
		const section = $(grid.wrapper).closest(".form-section")[0];
		if (!section) return [];
		return [...section.querySelectorAll('.frappe-control[data-fieldtype="Button"]')]
			.map((el) => grid.frm.fields_dict[el.dataset.fieldname])
			.filter(Boolean);
	}

	const plus = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';
	const download = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>';

	const pencil = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21.17 6.81a1 1 0 0 0-3.98-3.99L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5z"/><path d="m15 5 4 4"/></svg>';
	const chevron_up = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6"/></svg>';

	function open_picker(grid) {
		const picker = picker_of(grid);
		if (picker) return picker.pick(grid.frm, grid);
		grid.add_new_row();
		sync(grid);
	}

	function render_actions(grid, $host) {
		const frm = grid.frm;
		const $a = $host.find(".alt-tc__bar").empty();
		const picker = picker_of(grid);
		const n = (grid.get_data() || []).length;
		const same_label = $a.closest(".alt-tc-same-label").length; // the section heading names the table
		// an in-place-edit table keeps Frappe's own label above it (grid_row_views.js leaves it alone)
		const label = !same_label && !grid.df.in_place_edit && __(grid.df.label || "");
		if (label) $(`<span class="alt-tc__heading${grid.df.reqd ? " reqd" : ""}"></span>`).text(label).appendTo($a);
		if (!picker?.hide_line_items) {
			$('<span class="alt-rv-count"></span>').text(n === 1 ? __("1 item") : __("{0} items", [n])).appendTo($a);
		}
		$('<span class="alt-tc__spacer"></span>').appendTo($a);
		if (can_add(grid)) {
			if (picker) {
				$(`<button type="button" class="alt-tc__btn alt-tc__btn--primary">${plus}${esc(picker.label || __("Add Multiple"))}</button>`)
					.on("click", () => open_picker(grid)).appendTo($a);
			} else {
				const multiple = $(grid.wrapper).find(".grid-add-multiple-rows:not(.hidden)");
				if (multiple.length) {
					$(`<button type="button" class="alt-tc__btn alt-tc__btn--primary">${plus}${esc(multiple.text().trim() || __("Add Multiple"))}</button>`)
						.on("click", () => multiple.trigger("click")).appendTo($a);
				}
			}
		}
		moved_buttons(grid).forEach((ctrl) => {
			ctrl.$wrapper?.addClass("alt-tc-moved");
			if (!visible(ctrl.df, frm.doc, frm) || frm.doc.docstatus) return;
			$(`<button type="button" class="alt-tc__btn">${download}${esc(__(ctrl.df.label))}</button>`)
				.on("click", () => frm.script_manager.trigger(ctrl.df.fieldname, frm.doctype, frm.docname))
				.appendTo($a);
		});
		if (n && can_delete(grid)) {
			$(`<button type="button" class="alt-tc__link">${__("Clear all")}</button>`)
				.on("click", () => frappe.confirm(__("Remove all rows of {0}?", [__(grid.df.label)]), () => {
					frm.clear_table(grid.df.fieldname);
					frm.dirty();
					frm.refresh_field(grid.df.fieldname);
				})).appendTo($a);
		}
		$a.toggle(!!$a.children(":not(.alt-tc__spacer)").length);
	}

	function render_cards(grid, $host, st) {
		const rows = grid.get_data() || [];
		const list = $host.find(".alt-tc__list")[0];
		const layout = row_layout(grid, rows, $host);
		render_head(grid, $host, rows, layout);
		// cards of removed rows go; existing cards are kept (a control being typed in keeps its focus)
		for (const [name, card] of st.cards) {
			if (!rows.some((r) => r.name === name)) {
				card.el.remove();
				st.cards.delete(name);
			}
		}
		rows.forEach((row, i) => {
			let card = st.cards.get(row.name);
			if (!card) {
				card = make_card(grid, row);
				st.cards.set(row.name, card);
			}
			if (list.children[i] !== card.el) list.insertBefore(card.el, list.children[i] || null);
			update_card(grid, row, card, i, layout);
		});
		if (!rows.length) {
			list.querySelector(".alt-tc__empty")?.remove();
			list.insertAdjacentHTML("beforeend", empty_html(grid));
		} else list.querySelector(".alt-tc__empty")?.remove();
	}

	function render_header($host, cols) {
		const html = `<div class="alt-tc__no">${__("No.")}</div>
			${cols.map((c) => `<div class="alt-tc__td ${c.size}" title="${esc(c.label)}"><span class="${c.reqd ? "reqd" : ""}">${esc(c.label)}</span></div>`).join("")}
			<div class="alt-tc__acts"></div>`;
		const head = $host.find(".alt-tc__thead")[0];
		if (head.__html !== html) head.innerHTML = head.__html = html;
	}

	function empty_html(grid) {
		const picker = picker_of(grid);
		const what = picker?.noun || __(grid.df.label || "rows").toLowerCase();
		const hint = picker?.empty
			? picker.empty(grid.frm)
			: can_add(grid) ? __("Use {0} to add the first row.", [`<b>+ ${__("Add row")}</b>`]) : "";
		return `<div class="alt-tc__empty">
			<span class="alt-tc__empty-icon"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/></svg></span>
			<div class="alt-tc__empty-title">${esc(__("No {0} added yet", [what]))}</div>
			${hint ? `<div class="alt-tc__empty-text">${hint}</div>` : ""}
		</div>`;
	}

	function make_card(grid, row) {
		const el = document.createElement("div");
		el.className = "alt-tc__card";
		el.innerHTML = `<div class="alt-tc__row">
				<div class="alt-tc__no"></div>
				<div class="alt-tc__acts">
					<button type="button" class="alt-tc__edit"></button>
					<button type="button" class="alt-tc__del" title="${esc(__("Remove"))}" aria-label="${esc(__("Remove"))}"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg></button>
				</div>
			</div>
			<div class="alt-tc__grid"></div>`;
		el.querySelector(".alt-tc__del").addEventListener("click", () => {
			const grid_row = grid.grid_rows_by_docname?.[row.name];
			if (!grid_row) return;
			// grid_row_views.js option row_delete: ask first (ClickUp 14yr2e597h6)
			if (frappe.ui.form.alt_row_views?.[grid.df.options]?.row_delete) {
				frappe.confirm(__("Are you sure you want to delete this row?"), () => grid_row.remove());
			} else grid_row.remove();
		});
		const card = { el, cells: {}, controls: {}, heads: {}, open: false };
		el.querySelector(".alt-tc__edit").addEventListener("click", () => {
			card.open = !card.open;
			sync(grid);
		});
		return card;
	}

	function update_card(grid, row, card, i, layout) {
		const { frm } = grid;
		const el = card.el;
		el.classList.toggle("is-open", card.open);
		el.querySelector(".alt-tc__no").textContent = row.idx || i + 1;
		el.querySelector(".alt-tc__del").hidden = !can_delete(grid);

		const in_row = layout && !card.open;
		const has = (list) => (df) => list.some((d) => d.fieldname === df.fieldname);
		const shown = (list) => p.listed.filter((df) => has(list)(df) && visible(df, row, frm));
		const titled = !!(p.title && row[p.title.fieldname]);
		el.classList.toggle("is-titled", titled);
		// the Link itself, in the first column, while the row has no name yet
		const first = in_row && layout.lead && !titled ? shown([layout.lead]).filter((df) => df === p.main_link) : [];
		const compact = in_row
			? [...first, ...shown(layout.cols), ...shown(layout.lines)]
			: p.cells.filter((df) => visible(df, row, frm));
		const meta = in_row ? shown(layout.facts) : p.meta.filter((df) => visible(df, row, frm));
		// as in Frappe's row form, a section's depends_on covers its fields; an In List View field
		// follows its own only (as in the table), so opening a row never takes a field away
		const full = p.all.filter(({ df, section }) =>
			visible(df, row, frm) && (!section || in_list(df, grid) || visible(section, row, frm)));
		render_edit(grid, row, card, full, shown.filter((df) => !is_block(df, grid)));

		// the table row. While its fields are open below, its cells only show the values: one input per field
		const line = el.querySelector(".alt-tc__row");
		const cells = cols.map((col) => {
			const df = shown.find((f) => f.fieldname === col.fieldname);
			const text = !!df && df.fieldtype !== "Button" && (card.open || is_block(df, grid));
			const key = df ? `${cell_key(grid, row, df)}${text}` : "";
			let cell = card.cells[col.fieldname];
			if (!cell || cell.key !== key) {
				cell = card.cells[col.fieldname] = df ? make_cell(grid, row, df, { card, text }) : blank_cell();
				cell.key = key;
			}
			cell.el.classList.add("alt-tc__td", ...col.size.split(" ").filter(Boolean));
			cell.el.classList.toggle("is-main", !!df && df === p.main_link);
			cell.update(row);
			return cell.el;
		});
		place(line, [line.querySelector(".alt-tc__no"), ...cells, line.querySelector(".alt-tc__acts")]);

		const want = [];
		const add_cell = (df) => {
			const key = cell_key(grid, row, df);
			let cell = card.controls[df.fieldname];
			if (!cell || cell.key !== key) {
				cell = card.controls[df.fieldname] = make_cell(grid, row, df);
				cell.key = key;
			}
			cell.update(row);
			let column = "", line = "", tip = "";
			if (in_row) {
				const at = layout.cols.findIndex((d) => d.fieldname === df.fieldname);
				const below = layout.lines.findIndex((d) => d.fieldname === df.fieldname);
				const lead = layout.lead ? 1 : 0;
				column = below >= 0 ? (layout.text.includes(df.fieldname) ? String(2 + layout.main) : "2 / -3") : String(2 + (at < 0 ? 0 : at + lead));
				line = String(below >= 0 ? 2 + below : 1);
				if (below < 0 && !["Check", "Button"].includes(df.fieldtype)) tip = String(row[df.fieldname] ?? "");
				cell.el.classList.toggle("is-right", at >= layout.cols.length / 2);
			}
			cell.el.style.gridColumn = column;
			cell.el.style.gridRow = line;
			cell.el.title = tip;
			want.push(cell.el);
		};
		if (card.open) {
			let last = null;
			full.forEach(({ df, section }) => {
				if (section !== last) {
					last = section;
					if (section?.label) want.push(section_head(card, section));
				}
				add_cell(df);
			});
		}
		place(el.querySelector(".alt-tc__grid"), want);
	}

	// only nodes that are new or out of place are touched: focus stays where the user is typing
	function place(parent, want) {
		[...parent.children].forEach((node) => !want.includes(node) && node.remove());
		want.forEach((node, k) => {
			if (parent.children[k] !== node) parent.insertBefore(node, parent.children[k] || null);
		});
	}

	function render_edit(grid, row, card, full, inline) {
		const btn = card.el.querySelector(".alt-tc__edit");
		const missing = card.open ? [] : full
			.map(({ df }) => df)
			.filter((df) =>
				!inline.includes(df) && required(df, row, grid.frm) && !read_only(df, row, grid) &&
				!frappe.model.has_value(row.doctype, row.name, df.fieldname))
			.map((df) => __(df.label));
		let label = card.open ? __("Show less") : editable(grid) ? __("Edit all fields") : __("View all fields");
		if (missing.length) label += ` (${__("Required: {0}", [missing.join(", ")])})`;
		btn.title = label;
		btn.setAttribute("aria-label", label);
		btn.setAttribute("aria-expanded", String(card.open));
		btn.classList.toggle("has-missing", !!missing.length);
		const icon = card.open ? "up" : "pencil";
		if (btn.dataset.icon !== icon) {
			btn.dataset.icon = icon;
			btn.innerHTML = card.open ? chevron_up : pencil;
		}
	}

	function section_head(card, section) {
		const key = section.fieldname || section.label;
		if (!card.heads[key]) {
			const el = document.createElement("div");
			el.className = "alt-tc__section";
			el.textContent = __(section.label);
			card.heads[key] = el;
		}
		return card.heads[key];
	}

	// what a cell is built from: when one of these changes the cell is built again
	const cell_key = (grid, row, df) =>
		JSON.stringify([df.fieldtype, df.label, df.options, read_only(df, row, grid), required(df, row, grid.frm)]);

	const blank_cell = () => ({ el: document.createElement("div"), update() {} });

	// a value as one line of text in the table row
	function text_html(df, row) {
		const v = row[df.fieldname];
		if (df.fieldtype === "Check") {
			return `<div class="frappe-control" data-fieldtype="Check"><div class="checkbox"><label><input type="checkbox" disabled${cint(v) ? " checked" : ""}></label></div></div>`;
		}
		if (v == null || v === "") return '<span class="alt-tc__dash">—</span>';
		if (df.fieldtype === "Password") return "••••••";
		if (["Signature", "Geolocation"].includes(df.fieldtype)) return esc(__("Set"));
		if ([...LONG, ...BLOCK].includes(df.fieldtype)) {
			const text = String(v);
			const rich = ["Text Editor", "HTML Editor"].includes(df.fieldtype) || /<[a-z][^>]*>/i.test(text);
			// parsed in an inert document: nothing in the value runs or loads
			return esc(rich ? new DOMParser().parseFromString(text, "text/html").body.textContent : text);
		}
		return frappe.format(v, df, { inline: true }, row);
	}

	// opt (table row only): card, text = show the value, no input
	function make_cell(grid, row, df, opt) {
		if (opt && (opt.text || (df.fieldtype !== "Button" && read_only(df, row, grid)))) {
			const el = document.createElement("div");
			el.className = "alt-tc__cell";
			el.dataset.fieldname = df.fieldname;
			const block = is_block(df, grid) && !read_only(df, row, grid);
			el.innerHTML = block
				? `<button type="button" class="alt-tc__text is-action" title="${esc(__("Edit"))}"></button>`
				: '<div class="alt-tc__text"></div>';
			if (block) {
				el.firstChild.addEventListener("click", () => {
					opt.card.open = true;
					sync(grid);
					opt.card.controls[df.fieldname]?.el.querySelector("[contenteditable=true], textarea, input")?.focus();
				});
			}
			return {
				el,
				update(r) {
					const html = text_html(df, r);
					if (el.__html !== html) el.firstChild.innerHTML = el.__html = html;
					if (df.fieldtype !== "Check") el.title = el.textContent.trim();
				},
			};
		}
		const reqd = required(df, row, grid.frm);
		const el = document.createElement("div");
		el.className = "alt-tc__cell" + (LONG.includes(df.fieldtype) ? " is-wide" : "") + (reqd ? " is-reqd" : "") + (NUMERIC.includes(df.fieldtype) ? " is-num" : "") + (is_qty(df) ? " is-qty" : "");
		el.dataset.fieldname = df.fieldname;
		const label = `<div class="alt-tc__label">${esc(__(df.label)).trim()}${reqd ? '&nbsp;<span class="text-danger">*</span>' : ""}</div>`;
		if (df.fieldtype !== "Button" && read_only(df, row, grid)) {
			el.innerHTML = `${label}<div class="alt-tc__value"></div>`;
			return {
				el,
				update(r) {
					const v = r[df.fieldname];
					if (df.fieldtype === "Check") {
						el.querySelector(".alt-tc__value").innerHTML = `<span class="alt-tc__badge">${cint(v) ? __("Yes") : __("No")}</span>`;
						return;
					}
					el.querySelector(".alt-tc__value").innerHTML = v == null || v === ""
						? '<span class="alt-tc__dash">—</span>'
						: `<span class="alt-tc__badge">${frappe.format(v, df, { inline: true }, r)}</span>`;
				},
			};
		}
		const is_button = df.fieldtype === "Button"; // its label is on the button
		el.innerHTML = is_button || opt ? "" : label; // in the table row the column heading is the label
		const as_text = frappe.ui.form.alt_card_text?.[row.doctype]?.includes(df.fieldname);
		if (as_text) df = { ...df, fieldtype: "Small Text" };
		const body = document.createElement("div");
		body.className = "alt-tc__input";
		el.appendChild(body);
		const control = frappe.ui.form.make_control({
			df: { ...df, label: is_button ? df.label : "", description: "", placeholder: df.placeholder || (LONG.includes(df.fieldtype) ? __(df.label) : ""), read_only: 0, reqd: reqd ? 1 : 0 },
			parent: body,
			frm: grid.frm,
			doc: row,
			doctype: row.doctype,
			docname: row.name,
			render_input: true,
			only_input: true,
		});
		control.doctype = row.doctype;
		control.docname = row.name;
		control.doc = row;
		// filters set by the form script (frm.set_query), as Frappe's own table cells take them
		const get_query = grid.get_field(df.fieldname).get_query;
		if (get_query) control.get_query = get_query;
		if (as_text) {
			const show = control.set_formatted_input;
			control.set_formatted_input = (value) => show.call(control, frappe.ui.form.alt_plain_text(value));
		}
		control.refresh();
		if (opt) control.$input?.attr("aria-label", __(df.label));
		// numbers: − / + around the input
		if (["Int", "Float"].includes(df.fieldtype)) {
			body.classList.add("alt-tc__stepper");
			const step = (d) => {
				const v = Math.max(0, (flt(row[df.fieldname]) || 0) + d);
				// the input shows the stored value (a script may change or refuse it)
				frappe.model.set_value(row.doctype, row.name, df.fieldname, v).then(() => control.set_input(row[df.fieldname]));
			};
			$(`<button type="button" class="alt-tc__step" aria-label="${esc(__("Less"))}">−</button>`).on("click", () => step(-1)).prependTo(body);
			$(`<button type="button" class="alt-tc__step" aria-label="${esc(__("More"))}">+</button>`).on("click", () => step(1)).appendTo(body);
		}
		return {
			el,
			control,
			update(r) {
				control.doc = r;
				// an empty cell of the table row keeps its box, so it reads as a field to fill in
				const v = r[df.fieldname];
				el.classList.toggle("is-empty", v == null || v === "");
				// keep what the user is typing: only a focused input is left alone (after a click on
				// − / + the focus is on that button, and the number must follow)
				const active = document.activeElement;
				if (!(active && el.contains(active) && active.matches("input, textarea, select"))) control.refresh();
			},
		};
	}

	function render_foot(grid, $host) {
		const rows = grid.get_data() || [];
		const qty = qty_field(grid);
		const picker = picker_of(grid);
		const total = qty ? rows.reduce((a, r) => a + flt(r[qty.fieldname]), 0) : null;
		const total_label = picker?.total_label || __("Total {0}", [__(qty?.label || "")]);
		const $f = $host.find(".alt-tc__foot").html(`
			${picker?.hide_line_items ? "" : `<div class="alt-tc__stat"><span>${__("Line Items")}</span><b>${rows.length}</b></div>`}
			${qty ? `<div class="alt-tc__stat"><span>${esc(total_label)}</span><b>${format_number(total, null, 0)} <em class="alt-tc__auto">${__("Auto-calculated")}</em></b></div>` : ""}
			<span class="alt-tc__spacer"></span>`);
		if (can_add(grid) && !picker?.hide_more) {
			$(`<button type="button" class="btn alt-tc__add">+ ${esc(picker ? picker.more_label || __("Add more") : __("Add row"))}</button>`)
				.on("click", () => open_picker(grid))
				.appendTo($f);
		}
	}

	/* ---------------------------------------------------------------- hooks */

	// Frappe v16 does not expose the Grid class (frappe.ui.form.Grid is undefined): take it from the
	// first grid a form builds and wrap its refresh once. Grids built before that keep a debounced
	// refresh bound to the old method, so theirs is rebound too.
	function patch_grid(grid) {
		const proto = Object.getPrototypeOf(grid);
		if (!proto.__alt_tc_patched) {
			proto.__alt_tc_patched = true;
			const refresh = proto.refresh;
			proto.refresh = function (...args) {
				const out = refresh.apply(this, args);
				try {
					sync(this);
					watch(this);
				} catch (e) {
					console.error(e); // the grid stays as Frappe drew it
				}
				return out;
			};
		}
		const row = (grid.grid_rows || [])[0];
		if (row) patch_row(Object.getPrototypeOf(row));
		if (!grid.__alt_tc_bound) {
			grid.__alt_tc_bound = true;
			grid.debounced_refresh = frappe.utils.debounce(grid.refresh.bind(grid), 100);
		}
	}
	// A script opening a row's form (e.g. the handover's Damage Details on a Damaged row) gets the card
	// instead: the hidden grid's row form would put Frappe's freeze backdrop over the drawer.
	const cards_active = (grid) => !!grid?.frm && in_drawer(grid.frm);
	function focus_card(grid_row) {
		const card = grid_row.grid.__alt_tc?.cards.get(grid_row.doc?.name);
		if (!card) return;
		if (!card.open) {
			card.open = true; // the field asked for may not be In List View
			sync(grid_row.grid);
		}
		card.el.scrollIntoView({ block: "nearest", behavior: "smooth" });
		card.el.classList.add("is-flash");
		setTimeout(() => card.el.classList.remove("is-flash"), 1200);
		const fields = card.el.querySelector(".alt-tc__grid");
		const empty = [...fields.querySelectorAll(".alt-tc__input input, .alt-tc__input textarea, .alt-tc__input select")]
			.filter((input) => !input.value);
		(empty.find((input) => input.closest(".alt-tc__cell.is-reqd")) || empty[0])?.focus();
	}
	function patch_row(proto) {
		if (proto.__alt_tc_patched) return;
		proto.__alt_tc_patched = true;
		const toggle_view = proto.toggle_view;
		proto.toggle_view = function (show, callback) {
			if (show !== false && cards_active(this.grid)) {
				setTimeout(() => focus_card(this), 50);
				callback && callback();
				return this;
			}
			return toggle_view.apply(this, arguments);
		};
		const show_form = proto.show_form;
		proto.show_form = function () {
			if (cards_active(this.grid)) {
				setTimeout(() => focus_card(this), 50);
				return;
			}
			return show_form.apply(this, arguments);
		};
	}

	frappe.ui.form.alt_in_drawer = in_drawer;

	const grids_of = (frm) => Object.values(frm?.fields_dict || {}).map((f) => f.grid).filter(Boolean);

	// a value changed in a row (typed, fetched, set by a script): its card follows
	const watched = new Set();
	function watch(grid) {
		const cdt = grid.df.options;
		if (watched.has(cdt)) return;
		watched.add(cdt);
		let t = null;
		frappe.model.on(cdt, "*", (fieldname, value, doc) => {
			clearTimeout(t);
			t = setTimeout(() => {
				const g = cur_frm?.fields_dict?.[doc.parentfield]?.grid;
				if (g && g.df.options === cdt) sync(g);
			}, 30);
		});
	}

	// the drawer opens / closes around an already drawn form: show or drop the cards
	$(document).on("page-change", () => {
		setTimeout(() => {
			const frm = window.cur_frm;
			if (!frm || frappe.get_route()[0] !== "Form") return;
			grids_of(frm).forEach((g) => {
				patch_grid(g);
				watch(g);
				sync(g);
			});
		}, 60);
	});
	wide_screen.addEventListener("change", () => grids_of(window.cur_frm).forEach(sync));
	// every form refresh: patch (first time) and redraw; a parent value can change what a row shows
	// (depends_on on parent.*)
	$(document).on("form-refresh", (e, frm) => {
		grids_of(frm).forEach((g) => {
			patch_grid(g);
			watch(g);
			sync(g);
		});
	});
})();
