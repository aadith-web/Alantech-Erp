// Appraisal: "Create Promotion" on a submitted appraisal (ClickUp 14yr2e58nc7,
// setup/appraisal_promotion.py). Opens a new Employee Promotion with the employee, company and
// department filled in; HR completes and saves it. Hidden for Draft / Cancelled appraisals and for
// users who cannot create a promotion.
frappe.ui.form.on("Appraisal", {
	refresh(frm) {
		// "Increase" recommendation on a final appraisal: the manager / HR propose the new base
		// (ClickUp 14yr2e58rx8, alantech/doctype/salary_adjustment)
		if (frm.doc.docstatus === 1 && frm.doc.alt_recommendation === "Increase") {
			frm.add_custom_button(
				__("Salary Adjustment"),
				() =>
					frappe.model.open_mapped_doc({
						method: "alantech_erp.alantech.doctype.salary_adjustment.salary_adjustment.make_from_appraisal",
						frm,
					}),
				__("Create")
			);
		}
		if (frm.doc.docstatus !== 1 || !frappe.model.can_create("Employee Promotion")) return;
		frm.add_custom_button(
			__("Create Promotion"),
			() =>
				frappe.model.open_mapped_doc({
					method: "alantech_erp.setup.appraisal_promotion.make_promotion",
					frm,
				}),
			__("Create")
		);
	},
});

// Who may change which part (setup/appraisal_access.py, enforced on save):
//   Self Appraisal tab: only the employee being appraised.
//   KRAs tab and New Feedback: HR and the employee's reporting manager.
// Everyone else sees the KRAs and Feedback read-only.
const ALT_KRA_FIELDS = ["appraisal_template", "appraisal_kra", "goals", "remarks"];
const ALT_SELF_FIELDS = ["self_ratings", "reflections"];

function alt_appraisal_access(frm) {
	const employee = frm.doc.employee || "";
	if (!frm.alt_access || frm.alt_access.employee !== employee) {
		frm.alt_access = {
			employee,
			promise: frappe
				.xcall("alantech_erp.setup.appraisal_access.get_access", { employee })
				.catch(() => ({})),
		};
	}
	return frm.alt_access.promise;
}

function alt_patch_feedback_button() {
	const proto = window.hrms?.PerformanceFeedback?.prototype;
	if (!proto || proto.alt_patched) return;
	const can_create = proto.can_create;
	proto.can_create = async function () {
		if (this.frm?.doctype === "Appraisal") {
			const access = await alt_appraisal_access(this.frm);
			if (!access.can_give_feedback) return false;
		}
		return can_create.call(this);
	};
	proto.alt_patched = true;
}

async function alt_apply_appraisal_access(frm) {
	const access = await alt_appraisal_access(frm);
	const set_read_only = (fields, read_only) =>
		fields.forEach((f) => frm.set_df_property(f, "read_only", read_only ? 1 : 0));
	// submitted / cancelled appraisals are read-only anyway
	if (frm.doc.docstatus === 0) {
		set_read_only(ALT_KRA_FIELDS, !access.can_edit_kras);
		set_read_only(ALT_SELF_FIELDS, !access.can_self_appraise);
		// competence objectives (ClickUp 14yr2e58rx4): the appraisee, HR and the reporting manager
		set_read_only(["alt_competences"], !(access.can_self_appraise || access.can_edit_kras));
		// year-end ratings (ClickUp 14yr2e58rx6, setup/year_end_appraisal.py): self ratings by the
		// appraisee in Self Appraisal; manager ratings by the manager / HR in Manager Review / HR Review
		const state = frm.doc.workflow_state || "Self Appraisal";
		const can_self = access.can_self_appraise && state === "Self Appraisal";
		const can_manager = access.can_give_feedback && ["Manager Review", "HR Review"].includes(state);
		["alt_kpis", "alt_competences"].forEach((table) => {
			const grid = frm.fields_dict[table] && frm.fields_dict[table].grid;
			if (!grid) return;
			grid.update_docfield_property("self_rating", "read_only", can_self ? 0 : 1);
			grid.update_docfield_property("manager_rating", "read_only", can_manager ? 0 : 1);
		});
		// recommendation (ClickUp 14yr2e58rx7): the manager / HR in Manager Review / HR Review
		set_read_only(
			["alt_recommendation", "alt_recommendation_effective_date", "alt_recommendation_remarks"],
			!can_manager
		);
		// the appraisee keeps the table editable for their ratings; rows come from approved goals
		if (frm.fields_dict.alt_kpis) {
			frm.set_df_property("alt_kpis", "cannot_add_rows", 1);
			frm.set_df_property("alt_kpis", "cannot_delete_rows", 1);
		}
	}
}

alt_patch_feedback_button();
frappe.ui.form.on("Appraisal", {
	setup(frm) {
		frappe.require("performance.bundle.js", alt_patch_feedback_button);
		// only competences with a level for the employee's grade (setup/appraisal_competence.py)
		frm.set_query("competence", "alt_competences", (doc) => ({
			query: "alantech_erp.setup.appraisal_competence.competence_query",
			filters: { employee: doc.employee || "" },
		}));
	},
	onload(frm) {
		alt_apply_appraisal_access(frm);
	},
	refresh(frm) {
		alt_apply_appraisal_access(frm);
	},
	employee(frm) {
		alt_apply_appraisal_access(frm);
	},
});

// Competence objectives: Expected Level shown as soon as a competence is picked (set again on save)
frappe.ui.form.on("Appraisal Competence", {
	async competence(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.competence || !frm.doc.alt_employee_grade) return;
		const levels = await frappe.xcall("alantech_erp.setup.appraisal_competence.get_expected_level", {
			competence: row.competence,
			grade: frm.doc.alt_employee_grade,
		});
		frappe.model.set_value(cdt, cdn, "expected_level", levels || 0);
	},
});
