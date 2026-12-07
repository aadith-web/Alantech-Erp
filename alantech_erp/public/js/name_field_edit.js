// Records named by one of their fields (autoname "field:<x>", e.g. Branch, Department, Designation):
// Frappe hides that field once the record is saved, so the form shows nothing to edit and the only way
// to change it is the Rename dialog. Here the field stays visible and editable (when the DocType allows
// renaming and the user can write), and Save renames the record: the other changes are saved first,
// then the record is renamed with the same server call as the Rename dialog
// (frappe.model.rename_doc.update_document_title), which updates every link to it.
(() => {
	const name_field = (frm) => {
		const autoname = frm.meta?.autoname || "";
		if (!autoname.startsWith("field:") || frm.is_new() || !frm.toolbar?.can_rename?.()) return null;
		const fieldname = autoname.slice(6);
		return frm.fields_dict[fieldname] ? fieldname : null;
	};

	frappe.ui.form.on("*", {
		refresh(frm) {
			const fieldname = name_field(frm);
			if (fieldname) frm.toggle_display(fieldname, true);
		},
		validate(frm) {
			const fieldname = name_field(frm);
			frm.__alt_rename_to = null;
			if (!fieldname) return;
			const value = (frm.doc[fieldname] || "").trim();
			if (value && value !== frm.doc.name) {
				frm.__alt_rename_to = value;
				frm.doc[fieldname] = frm.doc.name; // saved as is; renamed after the save
			}
		},
		after_save(frm) {
			const new_name = frm.__alt_rename_to;
			frm.__alt_rename_to = null;
			if (!new_name) return;
			const title_field = frm.meta.title_field;
			const fieldname = name_field(frm);
			const title = !title_field ? null : title_field === fieldname ? new_name : frm.doc[title_field];
			return frm.toolbar.rename_document_title(new_name, title);
		},
	});
})();
