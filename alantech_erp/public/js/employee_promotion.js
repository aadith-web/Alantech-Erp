// Employee Promotion: Grade, Sub Band and Amount (ClickUp 14yr2e58nc6, setup/promotion_grade.py).
// Sub Band lists only the enabled sub bands of the chosen Grade; picking one fills the Amount with
// its Gross Amount (editable). The server checks the same and uses the Amount as Revised CTC on submit.
frappe.ui.form.on("Employee Promotion", {
	setup(frm) {
		frm.set_query("alt_sub_band", () => ({
			filters: { name: ["in", (frm.__alt_grade_bands || []).map((r) => r.sub_band)] },
		}));
	},
	refresh(frm) {
		alt_load_grade_bands(frm);
	},
	alt_grade(frm) {
		frm.set_value({ alt_sub_band: "", alt_amount: 0 });
		alt_load_grade_bands(frm);
	},
	alt_sub_band(frm) {
		const row = (frm.__alt_grade_bands || []).find((r) => r.sub_band === frm.doc.alt_sub_band);
		if (row) frm.set_value("alt_amount", row.gross_amount);
	},
	alt_amount(frm) {
		if (flt(frm.doc.alt_amount) < 0) {
			frappe.show_alert({ message: __("Amount cannot be negative."), indicator: "red" });
			frm.set_value("alt_amount", 0);
		}
	},
});

function alt_load_grade_bands(frm) {
	frm.__alt_grade_bands = [];
	if (!frm.doc.alt_grade) return;
	frappe
		.xcall("alantech_erp.setup.salary_structure_popup.get_grade_details", { grade: frm.doc.alt_grade })
		.then((d) => {
			frm.__alt_grade_bands = (d && d.sub_bands) || [];
			frm.set_df_property(
				"alt_sub_band",
				"description",
				frm.__alt_grade_bands.length
					? __("Sub bands of {0}: {1}", [frm.doc.alt_grade, frm.__alt_grade_bands.map((r) => r.sub_band).join(", ")])
					: __("Grade {0} has no enabled sub bands. Add them on the Employee Grade.", [frm.doc.alt_grade])
			);
		});
}

// Promotion Criteria (ClickUp 14yr2e58rxa, setup/promotion_criteria.py): the appraisal picker lists
// the employee's finalised appraisals; "Check Criteria" shows the inputs and what is not met before
// saving (the save itself is refused while a criterion is not met).
frappe.ui.form.on("Employee Promotion", {
	setup(frm) {
		frm.set_query("alt_appraisal", () => ({ filters: { employee: frm.doc.employee || "", docstatus: 1 } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.employee) {
			frm.add_custom_button(__("Check Criteria"), () => alt_check_criteria(frm, true));
		}
	},
	employee(frm) {
		frm.set_value("alt_appraisal", "");
		alt_check_criteria(frm, false);
	},
	promotion_date(frm) {
		alt_check_criteria(frm, false);
	},
	alt_appraisal(frm) {
		alt_check_criteria(frm, false);
	},
});

async function alt_check_criteria(frm, show) {
	if (!frm.doc.employee) return;
	let result;
	try {
		result = await frappe.xcall("alantech_erp.setup.promotion_criteria.check", { doc: frm.doc });
	} catch (e) {
		return;
	}
	Object.entries(result.values).forEach(([field, value]) => {
		if (field !== "alt_appraisal" || !frm.doc.alt_appraisal) frm.doc[field] = value;
	});
	frm.refresh_fields();
	if (!show) return;
	if (result.unmet.length) {
		frappe.msgprint({
			title: __("Promotion Criteria Not Met"),
			indicator: "red",
			message: "<ul>" + result.unmet.map((u) => `<li>${frappe.utils.escape_html(u)}</li>`).join("") + "</ul>",
		});
	} else {
		frappe.show_alert({ message: __("Promotion criteria: {0}", [frm.doc.alt_criteria_status]), indicator: "green" });
	}
}
