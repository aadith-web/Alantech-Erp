// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Development Plan / ICDP (ClickUp 14yr2e58rx5): "Get Skill Gaps" adds a row per skill gap.

frappe.ui.form.on("Development Plan", {
	setup(frm) {
		frm.set_query("training_event", "activities", () => ({
			filters: { docstatus: ["<", 2], event_status: ["!=", "Cancelled"] },
		}));
	},

	async get_skill_gaps(frm) {
		const gaps = await frappe.xcall("alantech_erp.alantech.doctype.development_plan.development_plan.get_skill_gaps", {
			employee: frm.doc.employee,
		});
		const present = new Set((frm.doc.activities || []).map((row) => row.skill));
		const added = gaps.filter((gap) => !present.has(gap.skill));
		added.forEach((gap) => {
			// a fresh plan starts with one empty row: fill it first
			const empty = (frm.doc.activities || []).find((row) => !row.skill && !row.action);
			const row = empty || frm.add_child("activities");
			Object.assign(row, { skill: gap.skill, current_level: gap.current_level, activity_type: "Training" });
		});
		frm.refresh_field("activities");
		frappe.show_alert({
			message: added.length
				? __("{0} skill gap(s) added: fill in the action and due date.", [added.length])
				: __("No new skill gaps: every skill of the designation and skill map is at 3 stars or more, or already listed."),
			indicator: added.length ? "green" : "blue",
		});
	},
});
