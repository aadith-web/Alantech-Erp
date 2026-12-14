// Item Category Master: one dialog that creates or edits a Category with its Sub Categories, Micro
// Categories, Attributes and Item Name Rule in one save (setup/item_category_chain.py). Each table has its own page.
// Loaded for the list (Add button) and the form (Edit Category Chain button on a Category).
// Page 1: Category, code, Sub Categories. Next.
// Page 2: Micro Categories (each names its Sub Category). Next.
// Page 3: Attributes, then the Item Name Rule builder (picks from the fields and attributes above). Create / Save.

frappe.listview_settings["Item Category Master"] = {
	onload(listview) {
		// the green Add button opens the chain dialog; the separate inner button is gone
		listview.page.set_primary_action(__("Add Item Category Master"), () => alantech_open_category_chain(listview));
	},
	// Frappe's list view resets the green button to a plain new-doc after onload, so the
	// click is handled here too: opening the chain dialog instead of the single-record form.
	primary_action(listview) {
		alantech_open_category_chain(listview);
	},
};

frappe.ui.form.on("Item Category Master", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.level === "Category") {
			// a saved Category is read-only here; changes go through Edit Category Chain
			frm.disable_form();
			frm.disable_save();
			frm.add_custom_button(__("Edit Category Chain"), () =>
				alantech_open_category_chain(null, frm.doc.name, () => frm.reload_doc())
			);
		}
	},
});

const ALANTECH_CHAIN_PAGES = {
	1: ["category_name", "category_code", "section_sub", "rows"],
	2: ["section_micro", "micro_rows"],
	3: ["section_attr", "attributes", "section_rule", "rule_builder"],
	4: ["section_values", "classification_builder"],
};
const ALANTECH_CHAIN_LAST_PAGE = 4;

const ALANTECH_RULE_SEPARATORS = {
	space: { label: "Space", value: " " },
	hyphen: { label: "Hyphen ( - )", value: " - " },
	slash: { label: "Slash ( / )", value: "/" },
	comma: { label: "Comma ( , )", value: ", " },
	none: { label: "None", value: "" },
};

// Splits a saved rule ("{Micro Category} {Concentration / Spec}") back into sequence parts and a separator.
function alantech_parse_rule(rule) {
	const parts = [];
	let gap = null;
	const pieces = (rule || "").split(/\{([^{}]+)\}/);
	pieces.forEach((piece, i) => {
		if (i % 2 === 1) {
			parts.push({ token: true, name: piece.trim() });
			return;
		}
		const isEdge = i === 0 || i === pieces.length - 1;
		if (isEdge) {
			if (piece.trim()) parts.push({ token: false, text: piece.trim() });
		} else if (gap === null) {
			gap = piece; // the first gap between two fields decides the separator
		}
	});
	const separator =
		Object.keys(ALANTECH_RULE_SEPARATORS).find((key) => ALANTECH_RULE_SEPARATORS[key].value === (gap ?? " ")) || "space";
	return { parts, separator };
}

// editCategory: name of an existing Category to edit its chain; onDone runs after a save.
function alantech_open_category_chain(listview, editCategory, onDone, preloaded) {
	if (editCategory && !preloaded) {
		// load the saved chain first, then open the dialog filled with it
		frappe.call({
			method: "alantech_erp.setup.item_category_chain.get_category_chain",
			args: { category: editCategory },
			callback(r) {
				alantech_open_category_chain(listview, editCategory, onDone, r.message || {});
			},
		});
		return;
	}
	preloaded = preloaded || {};
	let page = 1;
	let pageOne = {};
	let ruleParts = []; // [{token: true, name}] or [{token: false, text}], in order
	let ruleSeparator = "space";
	let allowed = {}; // "Sub > Micro" -> { attribute: [values] }

	const dialog = new frappe.ui.Dialog({
		title: editCategory ? __("Edit Category Chain") : __("Create Category Chain"),
		fields: [
			{ fieldname: "category_name", label: __("Category"), fieldtype: "Data", reqd: 1, default: preloaded.category_name, read_only: editCategory ? 1 : 0 },
			{ fieldname: "category_code", label: __("Category Code"), fieldtype: "Data", reqd: 1, default: preloaded.category_code, read_only: editCategory ? 1 : 0, description: __("Two letters or digits, e.g. CH") },
			{ fieldname: "section_sub", fieldtype: "Section Break", label: __("Sub Categories") },
			{
				fieldname: "rows",
				label: __("Sub Categories"),
				fieldtype: "Table",
				description: __("One row per Sub Category."),
				fields: [
					{ fieldname: "sub_category_name", label: __("Sub Category"), fieldtype: "Data", in_list_view: 1, reqd: 1 },
					{ fieldname: "sub_category_code", label: __("Code"), fieldtype: "Data", in_list_view: 1, reqd: 1 },
				],
			},
			{ fieldname: "section_micro", fieldtype: "Section Break", label: __("Micro Categories") },
			{
				fieldname: "micro_rows",
				label: __("Micro Categories"),
				fieldtype: "Table",
				description: __("One row per Micro Category. Leave empty if none."),
				fields: [
					{ fieldname: "sub_category_name", label: __("Under Sub Category"), fieldtype: "Select", options: "", in_list_view: 1, reqd: 1 },
					{ fieldname: "micro_category_name", label: __("Micro Category"), fieldtype: "Data", in_list_view: 1, reqd: 1 },
					{ fieldname: "micro_category_code", label: __("Code"), fieldtype: "Data", in_list_view: 1, reqd: 1 },
				],
			},
			{ fieldname: "section_attr", fieldtype: "Section Break", label: __("Attributes") },
			{
				fieldname: "attributes",
				label: __("Attributes"),
				fieldtype: "Table",
				description: __("Attributes every Classification under this Category uses, e.g. Concentration, Grade."),
				fields: [
					{ fieldname: "attribute", label: __("Attribute"), fieldtype: "Data", in_list_view: 1, reqd: 1 },
					{ fieldname: "attribute_type", label: __("Type"), fieldtype: "Select", options: "Dropdown list\nText", default: "Dropdown list", in_list_view: 1 },
					{ fieldname: "is_mandatory", label: __("Mandatory"), fieldtype: "Check", in_list_view: 1 },
				],
			},
			{ fieldname: "section_rule", fieldtype: "Section Break", label: __("Item Name Rule") },
			{ fieldname: "rule_builder", fieldtype: "HTML" },
			{ fieldname: "section_values", fieldtype: "Section Break", label: __("Allowed Values") },
			{ fieldname: "classification_builder", fieldtype: "HTML" },
		],
		size: "large",
		primary_action_label: __("Next"),
		primary_action() {
			if (page === 1) {
				// validate and keep page 1 while its fields are visible
				pageOne = dialog.get_values();
				if (!pageOne) return;
			}
			if (page < ALANTECH_CHAIN_LAST_PAGE) {
				show_page(page + 1);
				return;
			}
			create();
		},
	});

	function show_page(target) {
		page = target;
		if (target === 2) {
			// Under Sub Category lists only the Sub Categories entered on page 1
			const subNames = [...new Set((pageOne.rows || []).map((row) => (row.sub_category_name || "").trim()).filter(Boolean))];
			const grid = dialog.fields_dict.micro_rows.grid;
			grid.update_docfield_property("sub_category_name", "options", ["", ...subNames].join("\n"));
			dialog.set_df_property("micro_rows", "description", subNames.length
				? __("Pick the Sub Category each Micro Category belongs to: {0}", [subNames.join(", ")])
				: __("No Sub Categories were entered on the first page. Leave this table empty to skip Micro Categories."));
			grid.refresh();
		}
		Object.keys(ALANTECH_CHAIN_PAGES).forEach((p) => {
			ALANTECH_CHAIN_PAGES[p].forEach((f) => dialog.set_df_property(f, "hidden", Number(p) === target ? 0 : 1));
		});
		if (target === 3) {
			render_rule_builder();
		}
		if (target === 4) {
			render_classification_options();
		}
		const lastLabel = editCategory ? __("Save") : __("Create");
		dialog.get_primary_btn().text(target === ALANTECH_CHAIN_LAST_PAGE ? lastLabel : __("Next"));
	}

	// ---- Item Name Rule builder (page 3) ------------------------------------------------------

	function build_rule() {
		const separator = ALANTECH_RULE_SEPARATORS[ruleSeparator].value;
		return ruleParts.map((part) => (part.token ? `{${part.name}}` : part.text)).join(separator);
	}

	function render_rule_builder() {
		const esc = frappe.utils.escape_html;
		const attributeNames = (dialog.get_value("attributes") || []).map((row) => (row.attribute || "").trim()).filter(Boolean);
		const fieldNames = ["Category", "Sub Category", "Micro Category", ...attributeNames];
		const used = new Set(ruleParts.filter((part) => part.token).map((part) => part.name));
		const available = fieldNames.filter((name) => !used.has(name));

		const chips = available.length
			? available.map((name) => `<button class="btn btn-default btn-xs" data-act="add" data-name="${esc(name)}">+ ${esc(name)}</button>`).join(" ")
			: `<span class="text-muted">${__("All fields are in the sequence")}</span>`;

		const sequence = ruleParts.length
			? ruleParts.map((part, i) => `
				<div class="d-flex align-items-center justify-content-between border rounded p-2 mb-1">
					<span>${i + 1}. ${part.token ? esc(part.name) : `"${esc(part.text)}" <span class="text-muted">(text)</span>`}</span>
					<span>
						<button class="btn btn-default btn-xs" data-act="up" data-i="${i}" ${i === 0 ? "disabled" : ""}>↑</button>
						<button class="btn btn-default btn-xs" data-act="down" data-i="${i}" ${i === ruleParts.length - 1 ? "disabled" : ""}>↓</button>
						<button class="btn btn-default btn-xs" data-act="remove" data-i="${i}">${__("Remove")}</button>
					</span>
				</div>`).join("")
			: `<div class="text-muted">${__("Click a field above to add it to the name, in order.")}</div>`;

		const separatorOptions = Object.keys(ALANTECH_RULE_SEPARATORS)
			.map((key) => `<option value="${key}" ${key === ruleSeparator ? "selected" : ""}>${esc(ALANTECH_RULE_SEPARATORS[key].label)}</option>`)
			.join("");

		const html = `
			<div class="alantech-rule">
				<div class="mb-2"><b>${__("Available")}</b><div class="mt-1">${chips}</div></div>
				<div class="d-flex mb-3" style="gap:6px">
					<input type="text" class="form-control input-sm" data-act="text-input" placeholder="${__("Fixed text, e.g. Bearing")}">
					<button class="btn btn-default btn-xs" data-act="add-text">${__("Add text")}</button>
				</div>
				<div class="d-flex justify-content-between align-items-center mb-1">
					<b>${__("Item Name Sequence")}</b>
					<label class="mb-0">${__("Separator")}
						<select class="input-sm" data-act="separator">${separatorOptions}</select>
					</label>
				</div>
				${sequence}
				<div class="mt-3 text-muted">${__("Rule")}: <code>${esc(build_rule()) || "—"}</code></div>
			</div>`;

		const $wrapper = dialog.fields_dict.rule_builder.$wrapper;
		$wrapper.html(html);
		$wrapper.off("click.rule change.rule").on("click.rule", "[data-act]", function () {
			const $el = $(this);
			const act = $el.data("act");
			if (act === "add") {
				ruleParts.push({ token: true, name: $el.data("name") });
			} else if (act === "add-text") {
				const text = ($wrapper.find("[data-act=text-input]").val() || "").trim();
				if (!text) return;
				ruleParts.push({ token: false, text });
			} else if (act === "up" || act === "down") {
				const i = Number($el.data("i"));
				const j = act === "up" ? i - 1 : i + 1;
				if (j < 0 || j >= ruleParts.length) return;
				[ruleParts[i], ruleParts[j]] = [ruleParts[j], ruleParts[i]];
			} else if (act === "remove") {
				ruleParts.splice(Number($el.data("i")), 1);
			} else {
				return;
			}
			render_rule_builder();
		}).on("change.rule", "[data-act=separator]", function () {
			ruleSeparator = $(this).val();
			render_rule_builder();
		});
	}

	// ---- Item Classifications (page 4) ---------------------------------------------------------

	function micro_labels() {
		// "Sub Category > Micro Category", the same label the server uses to find each Micro Category
		const labels = (dialog.get_value("micro_rows") || [])
			.filter((row) => (row.sub_category_name || "").trim() && (row.micro_category_name || "").trim())
			.map((row) => `${row.sub_category_name.trim()} > ${row.micro_category_name.trim()}`);
		return [...new Set(labels)];
	}

	function dropdown_attribute_names() {
		return (dialog.get_value("attributes") || [])
			.filter((row) => (row.attribute || "").trim() && row.attribute_type !== "Text")
			.map((row) => row.attribute.trim());
	}

	function render_classification_options() {
		const esc = frappe.utils.escape_html;
		const attributeNames = dropdown_attribute_names();
		const labels = micro_labels();
		const $wrapper = dialog.fields_dict.classification_builder.$wrapper;
		if (!labels.length || !attributeNames.length) {
			$wrapper.html(`<div class="text-muted">${!labels.length
				? __("Add Micro Categories on page 2 first.")
				: __("Add a Dropdown list attribute on the previous page to list its values.")}</div>`);
			return;
		}

		const cards = labels.map((label) => {
			const rows = attributeNames.map((attr) => {
				const values = ((allowed[label] || {})[attr]) || [];
				const chips = values.map((value, i) =>
					`<button class="btn btn-default btn-xs" data-act="chip-remove" data-micro="${esc(label)}" data-attr="${esc(attr)}" data-i="${i}">${esc(value)} ×</button>`
				).join(" ");
				return `
					<div class="mb-3">
						<div><b>${esc(attr)}</b></div>
						<div class="mt-1 mb-1">${chips || `<span class="text-muted">${__("No values yet")}</span>`}</div>
						<input type="text" class="form-control input-sm" data-act="value-input" data-micro="${esc(label)}" data-attr="${esc(attr)}" placeholder="${__("Type a value and press Enter, or separate with commas")}">
					</div>`;
			}).join("");
			return `<div class="border rounded p-3 mb-3"><div class="mb-2"><b>${esc(label)}</b></div>${rows}</div>`;
		});
		$wrapper.html(cards.join(""));

		$wrapper.off("keydown.cls click.cls")
			.on("keydown.cls", "[data-act=value-input]", function (e) {
				if (e.key !== "Enter" && e.key !== ",") return;
				e.preventDefault();
				const $input = $(this);
				const label = $input.attr("data-micro");
				const attr = $input.attr("data-attr");
				allowed[label] = allowed[label] || {};
				const list = allowed[label][attr] = allowed[label][attr] || [];
				($input.val() || "").split(",").map((v) => v.trim()).filter(Boolean).forEach((v) => {
					if (!list.some((x) => x.toLowerCase() === v.toLowerCase())) list.push(v);
				});
				render_classification_options();
				// keep typing in the same box
				$wrapper.find("[data-act=value-input]").filter((_, el) =>
					$(el).attr("data-micro") === label && $(el).attr("data-attr") === attr
				).focus();
			})
			.on("click.cls", "[data-act=chip-remove]", function () {
				const $chip = $(this);
				const list = ((allowed[$chip.attr("data-micro")] || {})[$chip.attr("data-attr")]) || [];
				list.splice(Number($chip.attr("data-i")), 1);
				render_classification_options();
			});
	}

	// the allowed values as the server expects them: one row per Micro Category, attribute and value
	function flatten_allowed() {
		const labels = micro_labels();
		const attrs = dropdown_attribute_names();
		const out = [];
		labels.forEach((label) => attrs.forEach((attr) => {
			((allowed[label] || {})[attr] || []).forEach((value) =>
				out.push({ micro_category_name: label, attribute: attr, value, is_active: 1 })
			);
		}));
		return out;
	}

	// ---- saving -------------------------------------------------------------------------------

	function create() {
		const rows = (pageOne.rows || []).filter((row) => row.sub_category_name);
		const microRows = (dialog.get_value("micro_rows") || []).filter((row) => row.micro_category_name);
		const attributes = (dialog.get_value("attributes") || []).filter((row) => row.attribute);
		const classificationValues = flatten_allowed();
		frappe.call({
			method: "alantech_erp.setup.item_category_chain.create_category_chain",
			args: {
				category_name: pageOne.category_name,
				category_code: pageOne.category_code,
				naming_rule: build_rule(),
				rows: JSON.stringify(rows),
				micro_rows: JSON.stringify(microRows),
				attributes: JSON.stringify(attributes),
				classification_values: JSON.stringify(classificationValues),
			},
			freeze: true,
			callback(r) {
				dialog.hide();
				const made = r.message || {};
				frappe.show_alert({
					message: __("Saved {0}: {1} sub categories, {2} micro categories", [
						pageOne.category_name,
						made.sub_categories || 0,
						made.micro_categories || 0,
					]) + (made.classifications ? ` · ${made.classifications} ${__("classifications")}` : "")
						+ (made.classifications_skipped ? ` · ${made.classifications_skipped} ${__("skipped (already had one)")}` : ""),
					indicator: "green",
				});
				if (listview) listview.refresh();
				if (onDone) onDone();
			},
		});
	}

	// ---- opening ------------------------------------------------------------------------------

	dialog.show();
	show_page(1);

	if (editCategory) {
		// tables: set the grid's data and redraw it (Table fields ignore set_value)
		["rows", "micro_rows", "attributes"].forEach((fieldname) => {
			try {
				const field = dialog.fields_dict[fieldname];
				const rows = preloaded[fieldname] || [];
				field.df.data = rows;
				field.refresh();
				if (field.grid) {
					field.grid.df.data = rows;
					field.grid.data = rows;
					field.grid.reset_grid(); // drops the old row widgets and redraws from the data
				}
				console.log("alantech chain edit:", fieldname, rows.length, "rows; grid:", !!field.grid);
			} catch (e) {
				console.error("alantech chain edit:", fieldname, e);
				frappe.show_alert({ message: `Could not load ${fieldname}: ${e.message}`, indicator: "red" });
			}
		});
		const parsed = alantech_parse_rule(preloaded.naming_rule);
		ruleParts = parsed.parts;
		ruleSeparator = parsed.separator;
	}
}
