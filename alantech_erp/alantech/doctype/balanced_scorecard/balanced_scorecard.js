// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Balanced Scorecard (ClickUp 14yr2e58rx2): objective rows pick only the perspectives listed above.

frappe.ui.form.on("Balanced Scorecard", {
	setup(frm) {
		frm.set_query("perspective", "objectives", (doc) => ({
			filters: { name: ["in", (doc.perspectives || []).map((row) => row.perspective).filter(Boolean)] },
		}));
	},

	appraisal_cycle(frm) {
		if (frm.doc.appraisal_cycle && !frm.doc.scorecard_name) {
			frm.set_value("scorecard_name", frm.doc.appraisal_cycle);
		}
	},
});
