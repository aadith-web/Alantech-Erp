// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

const DELEGATION = "alantech_erp.alantech.doctype.approval_delegation.approval_delegation";

frappe.ui.form.on("Approval Delegation", {
	setup(frm) {
		frm.set_query("manager", () => ({
			query: `${DELEGATION}.user_query`,
			filters: { document_type: frm.doc.document_type, approver_role: frm.doc.approver_role },
		}));
		// only users who hold the approver's role(s)
		frm.set_query("delegate", () => ({
			query: `${DELEGATION}.user_query`,
			filters: {
				manager: frm.doc.manager,
				document_type: frm.doc.document_type,
				approver_role: frm.doc.approver_role,
			},
		}));
		frappe.xcall(`${DELEGATION}.document_types`).then((types) => {
			frm.set_query("document_type", () => ({ filters: { name: ["in", types] } }));
		});
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.manager) frm.set_value("manager", frappe.session.user);
	},

	refresh(frm) {
		// an approver delegates their own approvals; System Manager can do it for anyone
		const admin = frappe.user_roles.includes("System Manager");
		frm.set_df_property("manager", "read_only", admin ? 0 : 1);
		frm.toggle_display("approver_role", admin);
	},

	manager: (frm) => frm.set_value("delegate", null),
});
