// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

const DELEGATION = "alantech_erp.alantech.doctype.approval_delegation.approval_delegation";

frappe.ui.form.on("Approval Delegation", {
	setup(frm) {
		frm.set_query("manager", () => ({
			query: `${DELEGATION}.user_query`,
			filters: { document_type: frm.doc.document_type },
		}));
		// only users who hold the same approver role as the approver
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
		// the approver is the user; Administrator approves nothing, so picks whose approvals to delegate
		if (frm.is_new() && !frm.doc.manager && frappe.session.user !== "Administrator") {
			frm.set_value("manager", frappe.session.user);
		}
	},

	refresh(frm) {
		// an approver delegates their own approvals; System Manager can do it for anyone
		const admin = frappe.user_roles.includes("System Manager");
		frm.set_df_property("manager", "read_only", admin ? 0 : 1);
		show_shared_roles(frm);
	},

	manager: (frm) => scope_changed(frm),
	document_type: (frm) => scope_changed(frm),
});

function scope_changed(frm) {
	if (frm.doc.delegate) frm.set_value("delegate", null);
	show_shared_roles(frm);
}

// Says which role Delegate To is filtered by, and why the list is empty for someone who approves nothing
function show_shared_roles(frm) {
	frm.set_intro("");
	const { manager, document_type } = frm.doc;
	if (!frm.is_new() || !manager) return;
	frappe.xcall(`${DELEGATION}.approver_roles_of`, { user: manager, document_type }).then((roles) => {
		if (frm.doc.manager !== manager || frm.doc.document_type !== document_type) return; // changed meanwhile
		frm.set_intro("");
		if (roles.length) {
			frm.set_intro(__("Delegate To lists the users with the same role: {0}", [roles.map((r) => __(r)).join(", ")]), "blue");
		} else {
			frm.set_intro(
				__("{0} has no approver role for this document, so there is nothing to delegate.", [
					frappe.utils.escape_html(manager),
				]),
				"orange"
			);
		}
	});
}
