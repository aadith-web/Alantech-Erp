// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt
// Disciplinary Case (ClickUp 14yr2e58rwt, 14yr2e58rwu; approval: Reports To, then HR Manager): pickers and display only; every rule is
// checked again on the server.

const DC_METHOD = "alantech_erp.alantech.doctype.disciplinary_case.disciplinary_case";
// User link -> [hidden Employee field, "Name (ID)" field]
const DC_PEOPLE = {
	investigator: ["investigator_employee", "investigator_name"],
	approval_authority: ["approval_authority_employee", "approval_authority_name"],
};
// recorded by the committee, locked after the hearing (incl. the salary action, 14yr2e58rww)
const DC_DECISION_FIELDS = [
	"decision",
	"decided_on",
	"decision_reason",
	"salary_action_from",
	"hold_cycles",
	"reduction_amount",
	"deduction_component",
	"resumed_on",
];

frappe.ui.form.on("Disciplinary Case", {
	setup(frm) {
		frm.set_query("employee", () => ({ filters: { status: "Active" } }));
		// all active employees (with a login), except the employee the case is about
		frm.set_query("investigator", () => ({
			query: `${DC_METHOD}.employee_user_query`,
			filters: { employee: frm.doc.employee || "" },
		}));
		frm.set_query("deduction_component", () => ({
			filters: { type: "Deduction", disabled: 0 },
		}));
		// HR Manager reassigning the Reports To approver while step 1 waits
		frm.set_query("approval_authority", () => ({
			query: `${DC_METHOD}.employee_user_query`,
			filters: { employee: frm.doc.employee || "", exclude_user: frappe.session.user },
		}));
	},

	refresh(frm) {
		Object.keys(DC_PEOPLE).forEach((field) => dc_show_person_title(frm, field));
		dc_set_editable(frm);
		dc_letter_button(frm);
	},

	// new case: Investigator = the employee's Reports To, else the HR Manager
	employee(frm) {
		if (!frm.is_new()) return;
		if (!frm.doc.employee) {
			frm.set_value("investigator", "");
			return;
		}
		frappe
			.xcall(`${DC_METHOD}.get_default_investigator`, { employee: frm.doc.employee })
			.then((d) => {
				if (d.user) frappe.utils.add_link_title("User", d.user, d.label);
				return frm.set_value("investigator", d.user || "");
			});
	},

	// salary action defaults for the chosen decision (the server clears the others)
	decision(frm) {
		if (frm.doc.decision === "Salary Hold" && !frm.doc.hold_cycles) {
			frm.set_value("hold_cycles", 1);
		}
		if (frm.doc.decision === "Salary Reduction" && !frm.doc.deduction_component) {
			frm.set_value("deduction_component", "Disciplinary Deduction");
		}
	},

	suspended_from(frm) {
		if (frm.doc.suspended_from && !frm.doc.suspension_hold_cycles) {
			frm.set_value("suspension_hold_cycles", 1);
		}
	},

	investigator(frm) {
		dc_fill_person(frm, "investigator");
	},

	approval_authority(frm) {
		dc_fill_person(frm, "approval_authority");
	},
});

// "Employee Name (Employee ID)" straight away; the server sets it again on save
function dc_fill_person(frm, field) {
	const [employee_field, name_field] = DC_PEOPLE[field];
	if (!frm.doc[field]) {
		frm.set_value({ [employee_field]: "", [name_field]: "" });
		return;
	}
	frappe
		.xcall(`${DC_METHOD}.get_investigator_details`, { user: frm.doc[field] })
		.then((d) => frm.set_value({ [employee_field]: d.employee || "", [name_field]: d.label || "" }))
		.then(() => dc_show_person_title(frm, field));
}

// A User link shows the login (email). Show the employee name and ID instead, for these fields
// only: the User doctype itself is not changed.
function dc_show_person_title(frm, field) {
	const control = frm.fields_dict[field];
	const name_field = DC_PEOPLE[field][1];
	if (!control) return;
	control.is_title_link = () => true;
	if (frm.doc[field] && frm.doc[name_field]) {
		frappe.utils.add_link_title("User", frm.doc[field], frm.doc[name_field]);
		frm.refresh_field(field); // editable box and read-only view both use the title
	}
}

// Mirror the server's locks so the form does not offer what a save would refuse.
function dc_set_editable(frm) {
	const status = frm.doc.status || "Open";
	const is_hr = frappe.user.has_role(["HR Manager", "HR User", "System Manager"]);
	const is_authority = frm.doc.approval_authority === frappe.session.user;

	DC_DECISION_FIELDS.forEach((f) =>
		frm.set_df_property(f, "read_only", status === "Committee Hearing" ? 0 : 1)
	);
	frm.set_df_property(
		"approval_remarks",
		"read_only",
		(status === "Decision Pending Approval" && (is_authority || is_hr)) ||
			(status === "Pending HR Approval" && is_hr)
			? 0
			: 1
	);
	// suspension details: before Suspend only (Suspend itself is an HR Manager step)
	["suspended_from", "suspension_hold_cycles"].forEach((f) =>
		frm.set_df_property(
			f,
			"read_only",
			["Open", "Under Investigation"].includes(status) && is_hr ? 0 : 1
		)
	);
	// filled from Reports To by the server; only an HR Manager may hand step 1 to someone else
	frm.set_df_property(
		"approval_authority",
		"read_only",
		status === "Decision Pending Approval" && frappe.user.has_role("HR Manager") ? 0 : 1
	);

	// the approval authority (not HR) only writes Authority Remarks
	if (is_authority && !is_hr && status === "Decision Pending Approval") {
		frm.fields
			.filter((f) => f.df.fieldname !== "approval_remarks" && !f.df.read_only)
			.forEach((f) => frm.set_df_property(f.df.fieldname, "read_only", 1));
	}
}

// Generate Letter (ClickUp 14yr2e58rwv): HR, approved decision only (the server checks both again)
function dc_letter_button(frm) {
	if (frm.is_new() || frm.doc.status !== "Approved") return;
	if (!frappe.user.has_role(["HR Manager", "HR User", "System Manager"])) return;
	frm.add_custom_button(__("Generate Letter"), () => {
		const dialog = new frappe.ui.Dialog({
			title: __("Generate Disciplinary Letter"),
			fields: [
				{
					fieldname: "template",
					fieldtype: "Link",
					label: __("Template"),
					options: "Disciplinary Letter Template",
					reqd: 1,
					get_query: () => ({ filters: { enabled: 1 } }),
				},
				{
					fieldname: "language",
					fieldtype: "Select",
					label: __("Language"),
					options: "English\nArabic",
					default: "English",
					reqd: 1,
				},
			],
			primary_action_label: __("Generate"),
			primary_action(values) {
				frappe
					.xcall(`${DC_METHOD}.generate_letter`, { case: frm.doc.name, ...values })
					.then((r) => {
						dialog.hide();
						frappe.show_alert({ message: __("Letter {0} issued", [r.name]), indicator: "green" });
						window.open(r.file_url);
						frm.reload_doc();
					});
			},
		});
		dialog.show();
	});
}
