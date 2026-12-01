// Appraisal: "Create Promotion" on a submitted appraisal (ClickUp 14yr2e58nc7,
// setup/appraisal_promotion.py). Opens a new Employee Promotion with the employee, company and
// department filled in; HR completes and saves it. Hidden for Draft / Cancelled appraisals and for
// users who cannot create a promotion.
frappe.ui.form.on("Appraisal", {
	refresh(frm) {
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
	}
}

alt_patch_feedback_button();
frappe.ui.form.on("Appraisal", {
	setup() {
		frappe.require("performance.bundle.js", alt_patch_feedback_button);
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
