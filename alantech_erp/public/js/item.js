// Raw material items: Category > Sub Category > Micro Category picks, the item code and name from the
// Micro Category and its attribute values, and one input per attribute (setup/item_classification.py).
// Shown only for the Raw Material item group and its child groups.

const ALT_RAW_FIELDS = [
	"alt_item_type",
	"alt_category",
	"alt_sub_category",
	"alt_micro_category",
	"alt_item_classification_code",
	"alt_alias_name",
];
const ALT_VENDOR_ITEM = "Vendor specific item";
const ALT_SETUP_METHOD = "alantech_erp.setup.item_classification.get_micro_setup";
const ALT_PREVIEW_METHOD = "alantech_erp.setup.item_classification.get_item_preview";
const ALT_CHECK_METHOD = "alantech_erp.setup.item_classification.check_raw_material_group";
// the rows behind the attribute inputs: they hold the values and are saved with the item
const ALT_ATTRIBUTES_FIELD = "alt_attribute_values";

frappe.ui.form.on("Item", {
	setup(frm) {
		frm.set_query("alt_category", () => ({ filters: { level: "Category" } }));
		frm.set_query("alt_sub_category", () => ({
			filters: { level: "Sub Category", parent_item_category: frm.doc.alt_category || "" },
		}));
		frm.set_query("alt_micro_category", () => ({
			filters: { level: "Micro Category", parent_item_category: frm.doc.alt_sub_category || "" },
		}));
	},

	refresh(frm) {
		alantech_item_show_raw_fields(frm);
	},

	item_group(frm) {
		alantech_item_show_raw_fields(frm);
	},

	alt_item_type(frm) {
		alantech_item_lock_code(frm);
		alantech_item_show_code(frm);
	},

	alt_category(frm) {
		frm.set_value("alt_sub_category", "");
	},

	alt_sub_category(frm) {
		frm.set_value("alt_micro_category", "");
	},

	alt_micro_category(frm) {
		alantech_item_load_micro(frm);
	},
});

function alantech_item_show_raw_fields(frm) {
	if (!frm.doc.item_group) {
		frm._alt_raw = false;
		frm.toggle_display(ALT_RAW_FIELDS, false);
		alantech_item_show_attributes(frm);
		return;
	}
	frappe.call({
		method: ALT_CHECK_METHOD,
		args: { item_group: frm.doc.item_group },
		callback(r) {
			frm._alt_raw = !!r.message;
			frm.toggle_display(ALT_RAW_FIELDS, frm._alt_raw);
			// the Micro Category cannot change once the item exists: its code is already fixed
			frm.set_df_property("alt_category", "read_only", !frm.is_new());
			frm.set_df_property("alt_sub_category", "read_only", !frm.is_new());
			frm.set_df_property("alt_micro_category", "read_only", !frm.is_new());
			alantech_item_lock_code(frm);
			// a saved item already has its attribute rows; load the setup only to show their inputs
			if (frm.doc.alt_micro_category && !frm._alt_setup_attrs) {
				alantech_item_fetch_micro(frm, (setup) => {
					frm._alt_setup_attrs = setup.attributes || [];
					alantech_item_show_attributes(frm);
				});
			}
			alantech_item_show_attributes(frm);
			alantech_item_show_code(frm);
		},
	});
}

function alantech_item_is_generated(frm) {
	return !!frm._alt_raw && frm.doc.alt_item_type !== ALT_VENDOR_ITEM && frm.is_new();
}

function alantech_item_lock_code(frm) {
	const generated = alantech_item_is_generated(frm);
	frm.set_df_property("item_code", "read_only", generated);
	frm.set_df_property(
		"item_code",
		"description",
		generated ? "Generated from the Micro Category: prefix + next free serial. Fixed on save." : ""
	);
}

// Fetch the setup of the picked Micro Category and call back with it
function alantech_item_fetch_micro(frm, done) {
	frappe.call({
		method: ALT_SETUP_METHOD,
		args: { micro_category: frm.doc.alt_micro_category },
		callback(r) {
			done(r.message || {});
		},
	});
}

// One input per attribute of the classification: a dropdown of its Active values, or a text box.
// The rows behind them (alt_attribute_values) keep the values and are saved with the item.
function alantech_item_show_attributes(frm) {
	const grid = frm.get_field(ALT_ATTRIBUTES_FIELD).$wrapper;
	grid.hide();
	if (!frm._alt_editor_attr) {
		// a full-width row in the form's field grid; hidden while empty, or the empty box takes a
		// grid cell and pushes the next fields (HSN/SAC, Maintain Stock, ...) out of line
		frm._alt_editor_attr = $('<div class="alt-item-attributes" style="grid-column: 1 / -1"></div>')
			.hide()
			.insertAfter(grid);
	}
	const editor = frm._alt_editor_attr;
	editor.empty().hide();
	const attributes = frm._alt_setup_attrs || [];
	if (!frm._alt_raw || !frm.doc.alt_micro_category || !attributes.length) {
		return;
	}
	editor.show();
	// Frappe's own controls, so the attributes look and behave like the other fields of the form
	attributes.forEach((attribute) => {
		const row = (frm.doc[ALT_ATTRIBUTES_FIELD] || []).find((r) => r.attribute === attribute.attribute);
		const isText = attribute.attribute_type === "Text";
		const $column = $('<div class="col-xs-12"></div>').appendTo(editor);
		const control = frappe.ui.form.make_control({
			parent: $column,
			render_input: true,
			df: {
				fieldtype: isText ? "Data" : "Select",
				label: attribute.attribute,
				reqd: attribute.is_mandatory ? 1 : 0,
				options: isText ? "" : ["", ...(attribute.values || [])].join("\n"),
				onchange() {
					if (!row) return;
					row.value = (control.get_value() || "").trim();
					frm.dirty();
					alantech_item_show_code(frm);
				},
			},
		});
		control.set_value((row && row.value) || "");
	});
}

// The item code and the rule-based name, from the Micro Category and the values picked so far
function alantech_item_show_code(frm) {
	if (!frm.doc.alt_micro_category || !alantech_item_is_generated(frm)) {
		// clear a previewed code only on a new item; a saved item keeps its code
		if (frm.is_new() && frm._alt_generated_code && frm.doc.item_code === frm._alt_generated_code) {
			frm.set_value("item_code", "");
		}
		frm._alt_generated_code = null;
		return;
	}
	const attributes = (frm.doc[ALT_ATTRIBUTES_FIELD] || []).map((row) => ({ attribute: row.attribute, value: row.value || "" }));
	frappe.call({
		method: ALT_PREVIEW_METHOD,
		args: { micro_category: frm.doc.alt_micro_category, attributes: JSON.stringify(attributes) },
		callback(r) {
			const preview = r.message || {};
			const previousCode = frm._alt_generated_code;
			frm._alt_generated_code = preview.item_code;
			frm.set_value("item_code", preview.item_code);
			if (preview.item_name) {
				frm.set_value("item_name", preview.item_name);
			} else if (frm.doc.item_name === previousCode || frm.doc.item_name === preview.item_code) {
				// no Item Name Rule: the name is typed by hand, never the code
				frm.set_value("item_name", "");
			}
		},
	});
}

function alantech_item_load_micro(frm) {
	if (!frm.doc.alt_micro_category) {
		frm.clear_table(ALT_ATTRIBUTES_FIELD);
		frm.refresh_field(ALT_ATTRIBUTES_FIELD);
		frm.set_value("alt_item_classification_code", "");
		frm._alt_setup_attrs = [];
		alantech_item_show_attributes(frm);
		return;
	}
	alantech_item_fetch_micro(frm, (setup) => {
		frm.set_value("alt_item_classification_code", setup.prefix || "");
		frm._alt_setup_attrs = setup.attributes || [];
		if (setup.status === "Draft") {
			frappe.show_alert({
				message: __("The classification for this Micro Category is a Draft. Its attributes are not used until it is published."),
				indicator: "orange",
			});
		} else if (setup.status === "Not configured") {
			frappe.show_alert({
				message: __("This Micro Category is not configured yet. Set up its classification first."),
				indicator: "orange",
			});
		}

		// attributes are optional: only the Micro Categories with a Live classification have them
		frm.clear_table(ALT_ATTRIBUTES_FIELD);
		(setup.attributes || []).forEach((row) => {
			frm.add_child(ALT_ATTRIBUTES_FIELD, {
				attribute: row.attribute,
				is_mandatory: row.is_mandatory,
				allowed_values: row.allowed_values,
			});
		});
		frm.refresh_field(ALT_ATTRIBUTES_FIELD);
		alantech_item_show_attributes(frm);
		alantech_item_show_code(frm);
	});
}
