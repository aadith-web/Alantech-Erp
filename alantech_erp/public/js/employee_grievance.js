// Employee Grievance: raise it on a Disciplinary Case (ClickUp 14yr2e58rwy). The server checks that
// the grievance is raised by the employee the case is about and records it on the case.
frappe.ui.form.on("Employee Grievance", {
	setup(frm) {
		frm.set_query("alt_disciplinary_case", () => ({
			query: "alantech_erp.alantech.doctype.disciplinary_case.grievance.case_query",
			filters: { employee: frm.doc.raised_by || "" },
		}));
	},
	alt_disciplinary_case(frm) {
		if (frm.doc.alt_disciplinary_case && !frm.doc.grievance_against) {
			frm.set_value("grievance_against_party", "Disciplinary Case");
			frm.set_value("grievance_against", frm.doc.alt_disciplinary_case);
		}
	},
});
