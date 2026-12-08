// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Salary Adjustment (ClickUp 14yr2e58rx8): only finalised appraisals recommending Increase; the band
// and the increase are worked out on save (salary_adjustment.py).

frappe.ui.form.on("Salary Adjustment", {
	setup(frm) {
		frm.set_query("appraisal", () => ({
			filters: { docstatus: 1, alt_recommendation: "Increase" },
		}));
	},

	refresh(frm) {
		if (frm.doc.band_min || frm.doc.band_max) {
			const fmt = (v) => format_currency(v, frappe.defaults.get_default("currency"));
			frm.set_intro(
				frm.doc.band_max
					? __("Band of grade {0}: {1} to {2}", [frm.doc.grade, fmt(frm.doc.band_min), fmt(frm.doc.band_max)])
					: __("Band of grade {0}: {1} or more", [frm.doc.grade, fmt(frm.doc.band_min)]),
				"blue"
			);
		}
	},
});
