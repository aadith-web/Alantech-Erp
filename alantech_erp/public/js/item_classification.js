// Item Classification form, laid out like the item builder's Step 2 (Values): the Category's
// attributes as buttons, the values of the picked attribute with Add Value and an Active switch,
// and an Add attribute box that saves the attribute into the Category. Publish makes it Live;
// Copy Values From copies from a Live classification of the same Category
// (alantech/doctype/item_classification/item_classification.py).

const ALT_PUBLISH_METHOD = "alantech_erp.alantech.doctype.item_classification.item_classification.publish_classification";
const ALT_VALUES_METHOD = "alantech_erp.alantech.doctype.item_classification.item_classification.get_classification_values";
const ALT_ATTRIBUTES_METHOD = "alantech_erp.alantech.doctype.item_classification.item_classification.get_category_attributes";
const ALT_ADD_ATTRIBUTE_METHOD = "alantech_erp.alantech.doctype.item_classification.item_classification.add_category_attribute";

frappe.ui.form.on("Item Classification", {
	setup(frm) {
		frm.set_query("copy_from", () => ({
			filters: { status: "Live", category: frm.doc.category || "", name: ["!=", frm.doc.name || ""] },
		}));
	},

	micro_category(frm) {
		alantech_load_attributes(frm);
	},

	refresh(frm) {
		alantech_hide_tables(frm);
		alantech_load_attributes(frm);
		if (!frm.is_new()) {
			if (frm.doc.status !== "Live") {
				frm.add_custom_button(__("Publish"), () => alantech_publish(frm)).addClass("btn-primary");
			}
			frm.add_custom_button(__("Copy Values From"), () => alantech_copy_values(frm));
		}
	},
});

// The grid tables are replaced by the editor below; their rows are still the data.
function alantech_hide_tables(frm) {
	frm.get_field("attributes").$wrapper.hide();
	frm.get_field("attribute_values").$wrapper.hide();
	// hide the whole Attributes section (its heading and the table); the editor replaces it
	frm.get_field("attributes").$wrapper.closest(".form-section").hide();
	if (!frm._alt_editor) {
		frm._alt_editor = $('<div class="alt-classification-editor"></div>').insertAfter(frm.get_field("attribute_values").$wrapper);
		frm._alt_editor.on("click", "[data-action]", (event) => alantech_on_action(frm, $(event.currentTarget)));
		frm._alt_editor.on("change", "[data-action='toggle']", (event) => alantech_on_action(frm, $(event.currentTarget)));
		frm._alt_editor.on("keydown", ".alt-new-value", (event) => {
			if (event.key === "Enter") {
				event.preventDefault();
				alantech_on_action(frm, frm._alt_editor.find("[data-action='add']"));
			}
		});
	}
}

function alantech_load_attributes(frm) {
	if (!frm.doc.micro_category) {
		frm._alt_attributes = null;
		alantech_render(frm);
		return;
	}
	frappe.call({
		method: ALT_ATTRIBUTES_METHOD,
		args: { micro_category: frm.doc.micro_category },
		callback(r) {
			const setup = r.message || {};
			frm._alt_category_name = setup.category_name || "";
			frm._alt_attributes = setup.attributes || [];
			if (!frm._alt_active || !frm._alt_attributes.some((a) => a.attribute === frm._alt_active)) {
				frm._alt_active = frm._alt_attributes.length ? frm._alt_attributes[0].attribute : null;
			}
			alantech_render(frm);
		},
	});
}

function alantech_values_of(frm, attribute) {
	return (frm.doc.attribute_values || []).filter((row) => row.attribute === attribute);
}

function alantech_render(frm) {
	if (!frm._alt_editor) {
		return;
	}
	const esc = frappe.utils.escape_html;
	const attributes = frm._alt_attributes;
	const editable = frm.doc.status !== "Live";

	if (!frm.doc.micro_category) {
		frm._alt_editor.html(`<p class="text-muted">${__("Pick a Micro Category to set its values.")}</p>`);
		return;
	}
	if (!attributes) {
		frm._alt_editor.html("");
		return;
	}

	const addForm = `
		<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0 12px;">
			<input type="text" class="form-control alt-new-attribute" placeholder="${__("New attribute, e.g. Liquid / Solid")}"
				style="flex:1;min-width:180px;">
			<select class="form-control alt-new-attribute-type" style="width:auto;">
				<option value="Dropdown list">${__("Dropdown list")}</option>
				<option value="Text">${__("Text")}</option>
			</select>
			<label class="small" style="margin:0;"><input type="checkbox" class="alt-new-attribute-mandatory"> ${__("Mandatory")}</label>
			<button type="button" class="btn btn-default" data-action="add-attribute">${__("Add Attribute")}</button>
		</div>`;

	if (!attributes.length) {
		frm._alt_editor.html(
			`<p class="text-muted">${__("This Category has no attributes yet. Add the first one below.")}</p>${addForm}`
		);
		return;
	}

	const list = attributes
		.map((attribute) => {
			const active = alantech_values_of(frm, attribute.attribute).filter((row) => row.is_active).length;
			const selected = attribute.attribute === frm._alt_active ? " btn-primary" : " btn-default";
			const label = attribute.attribute_type === "Text" ? __("Text") : `${active} ${__("values")}`;
			return `<button type="button" class="btn btn-sm${selected}" data-action="select" data-attr="${esc(attribute.attribute)}"
				style="margin:0 6px 6px 0;">${esc(attribute.attribute)} <span class="small">· ${label}</span></button>`;
		})
		.join("");

	const current = attributes.find((a) => a.attribute === frm._alt_active) || attributes[0];
	let panel = "";
	if (current.attribute_type === "Text") {
		panel = `<p class="text-muted">${__("Text attribute: items type any value, so there are no values to list.")}</p>`;
	} else {
		const rows = alantech_values_of(frm, current.attribute)
			.map(
				(row) => `<tr>
					<td>${esc(row.value || "")}</td>
					<td class="text-center"><input type="checkbox" data-action="toggle" data-name="${esc(row.name)}"
						${row.is_active ? "checked" : ""} ${editable ? "" : "disabled"}></td>
					<td class="text-right"><button type="button" class="btn btn-xs btn-default" data-action="delete"
						data-name="${esc(row.name)}" ${editable ? "" : "disabled"}>${__("Delete")}</button></td>
				</tr>`
			)
			.join("");
		panel = `
			<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Value")}</th><th class="text-center">${__("Active")}</th><th></th></tr></thead>
				<tbody>${rows || `<tr><td colspan="3" class="text-muted">${__("No values yet.")}</td></tr>`}</tbody>
			</table>
			<div style="display:flex;gap:8px;align-items:center;">
				<input type="text" class="form-control alt-new-value" placeholder="${__("Add a value")}" ${
					editable ? "" : "disabled"
				} style="flex:1;">
				<button type="button" class="btn btn-default" data-action="add" ${editable ? "" : "disabled"}>${__(
					"Add Value"
				)}</button>
			</div>`;
	}

	frm._alt_editor.html(`
		<div style="margin-bottom:12px;">
			<p class="text-muted small" style="margin-bottom:6px;">${__("Attributes of {0}", [esc(frm._alt_category_name || "")])}</p>
			${list}
			${addForm}
		</div>
		<div>
			<h5 style="margin-top:4px;">${esc(current.attribute)}
				<span class="text-muted small">· ${current.attribute_type}${current.is_mandatory ? " · " + __("Mandatory") : ""}</span></h5>
			${panel}
		</div>`);
}

function alantech_on_action(frm, element) {
	const action = element.data("action");
	if (action === "select") {
		frm._alt_active = element.data("attr");
		alantech_render(frm);
		return;
	}
	if (action === "add-attribute") {
		const name = (frm._alt_editor.find(".alt-new-attribute").val() || "").trim();
		if (!name) {
			return;
		}
		frappe.call({
			method: ALT_ADD_ATTRIBUTE_METHOD,
			args: {
				micro_category: frm.doc.micro_category,
				attribute: name,
				attribute_type: frm._alt_editor.find(".alt-new-attribute-type").val(),
				is_mandatory: frm._alt_editor.find(".alt-new-attribute-mandatory").is(":checked") ? 1 : 0,
			},
			callback() {
				frm._alt_active = name;
				frappe.show_alert({ message: __("Added {0}. Its values can be added now.", [name]), indicator: "green" });
				alantech_load_attributes(frm);
			},
		});
		return;
	}
	if (action === "add") {
		const input = frm._alt_editor.find(".alt-new-value");
		const value = (input.val() || "").trim();
		if (!value || !frm._alt_active) {
			return;
		}
		const key = value.toLowerCase();
		if (alantech_values_of(frm, frm._alt_active).some((row) => (row.value || "").trim().toLowerCase() === key)) {
			frappe.show_alert({ message: __("{0} is already listed.", [value]), indicator: "orange" });
			return;
		}
		frm.add_child("attribute_values", { attribute: frm._alt_active, value, is_active: 1 });
		frm.dirty();
		alantech_render(frm);
		frm._alt_editor.find(".alt-new-value").focus();
		return;
	}
	if (action === "toggle") {
		const row = (frm.doc.attribute_values || []).find((r) => r.name === element.data("name"));
		if (row) {
			row.is_active = element.is(":checked") ? 1 : 0;
			frm.dirty();
		}
		alantech_render(frm);
		return;
	}
	if (action === "delete") {
		const row = (frm.doc.attribute_values || []).find((r) => r.name === element.data("name"));
		if (row) {
			frm.doc.attribute_values = frm.doc.attribute_values.filter((r) => r !== row);
			frappe.model.clear_doc(row.doctype, row.name);
			frm.dirty();
		}
		alantech_render(frm);
	}
}

function alantech_publish(frm) {
	const publish = () =>
		frappe.call({
			method: ALT_PUBLISH_METHOD,
			args: { name: frm.doc.name },
			freeze: true,
			callback() {
				frappe.show_alert({ message: __("Published. The Item form now uses these attributes."), indicator: "green" });
				frm.reload_doc();
			},
		});
	// publish what is on the screen: save first if anything changed
	if (frm.is_dirty()) {
		frm.save().then(publish);
	} else {
		publish();
	}
}

function alantech_copy_values(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Copy Values From"),
		fields: [
			{
				fieldname: "source",
				label: __("Classification"),
				fieldtype: "Link",
				options: "Item Classification",
				reqd: 1,
				// only Live classifications of the same Category can be copied from
				get_query: () => ({
					filters: { name: ["!=", frm.doc.name], status: "Live", category: frm.doc.category || "" },
				}),
			},
			{
				fieldname: "note",
				fieldtype: "HTML",
				options: `<p class="text-muted">${__(
					"Copies the values of attributes that this classification also has. Values already here are kept."
				)}</p>`,
			},
		],
		primary_action_label: __("Copy"),
		primary_action(values) {
			frappe.call({
				method: ALT_VALUES_METHOD,
				args: { classification: values.source },
				callback(r) {
					const source = r.message || { attributes: [], values: [] };
					const here = new Set((frm._alt_attributes || []).map((row) => row.attribute));
					const skipped = new Set();
					let copied = 0;
					(source.values || []).forEach((value) => {
						if (!here.has(value.attribute)) {
							skipped.add(value.attribute);
							return;
						}
						const key = (value.value || "").trim().toLowerCase();
						const exists = alantech_values_of(frm, value.attribute).some(
							(row) => (row.value || "").trim().toLowerCase() === key
						);
						if (exists) {
							return;
						}
						frm.add_child("attribute_values", {
							attribute: value.attribute,
							value: value.value,
							is_active: value.is_active,
						});
						copied += 1;
					});
					frm.dirty();
					dialog.hide();
					alantech_render(frm);
					const note = skipped.size
						? __("Not copied, this Category has no such attribute: {0}", [[...skipped].join(", ")])
						: "";
					frappe.show_alert({
						message: __("Copied {0} values. Save to keep them.", [copied]) + (note ? " " + note : ""),
						indicator: "green",
					});
				},
			});
		},
	});
	dialog.show();
}
