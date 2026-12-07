// Goal > Scorecard Objective (ClickUp 14yr2e58rx2): only objectives of the goal's Appraisal Cycle.
// Goal as KPI (ClickUp 14yr2e58rx3): weight total headline; a sub-goal takes its parent's objective.
frappe.ui.form.on("Goal", {
	setup(frm) {
		frm.set_query("alt_scorecard_objective", (doc) => ({
			filters: doc.appraisal_cycle ? { appraisal_cycle: doc.appraisal_cycle } : {},
		}));
	},

	refresh(frm) {
		show_weight_total(frm);
	},

	appraisal_cycle(frm) {
		if (frm.doc.alt_scorecard_objective && !frm.doc.parent_goal) frm.set_value("alt_scorecard_objective", "");
		show_weight_total(frm);
	},

	employee(frm) {
		show_weight_total(frm);
	},

	async parent_goal(frm) {
		if (!frm.doc.parent_goal) return;
		const { message } = await frappe.db.get_value("Goal", frm.doc.parent_goal, "alt_scorecard_objective");
		frm.set_value("alt_scorecard_objective", (message && message.alt_scorecard_objective) || "");
		frm.set_value("alt_weight", 0);
	},
});

function show_weight_total(frm) {
	if (!frm.doc.employee || !frm.doc.appraisal_cycle) {
		frm.dashboard.clear_headline();
		return;
	}
	frappe
		.call({
			method: "alantech_erp.setup.goal_kpi.get_weight_total",
			args: { employee: frm.doc.employee, appraisal_cycle: frm.doc.appraisal_cycle },
		})
		.then(({ message: total }) => {
			const ok = Math.abs(total - 100) < 0.001;
			frm.dashboard.set_headline(
				__("Weights of {0}'s goals in {1}: {2}% of 100%{3}", [
					frappe.utils.escape_html(frm.doc.employee_name || frm.doc.employee),
					frappe.utils.escape_html(frm.doc.appraisal_cycle),
					format_number(total, null, 2),
					ok ? "" : " " + __("(must total 100% before submitting)"),
				]),
				ok ? "green" : "orange"
			);
		});
}
