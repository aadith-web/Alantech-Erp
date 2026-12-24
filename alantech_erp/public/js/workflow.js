// Workflow: Approval Steps build the States and Transitions on the server (setup/approval_workflow.py), so a
// new workflow with steps is saved without filling those tables. Frappe's form stops a save with empty
// tables before the server is asked, so they are filled from the server first.
frappe.ui.form.on("Workflow", {
	setup(frm) {
		const save = frm.save.bind(frm);
		frm.save = async function (...args) {
			if (alt_has_steps(frm) && !(frm.doc.states || []).length) {
				const rows = await frappe.xcall("alantech_erp.setup.approval_workflow.preview", { doc: frm.doc });
				for (const table of ["states", "transitions"]) {
					frm.clear_table(table);
					rows[table].forEach((row) => frm.add_child(table, row));
					frm.refresh_field(table);
				}
			}
			return save(...args);
		};
	},
	refresh: (frm) => alt_tables_from_steps(frm),
	document_type: (frm) => alt_tables_from_steps(frm),
});

frappe.ui.form.on("Approval Flow Step", {
	alt_approval_steps_add: (frm) => alt_tables_from_steps(frm),
	alt_approval_steps_remove: (frm) => alt_tables_from_steps(frm),
});

function alt_has_steps(frm) {
	return (frm.doc.alt_approval_steps || []).length > 0;
}

function alt_tables_from_steps(frm) {
	const reqd = alt_has_steps(frm) ? 0 : 1;
	frm.set_df_property("states", "reqd", reqd);
	frm.set_df_property("transitions", "reqd", reqd);
}
