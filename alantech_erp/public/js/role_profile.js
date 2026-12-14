// Role Profile: Frappe shows the roles editor to System Manager only; HR Manager, HR User and
// Managing Director manage role profiles too (setup/user_management.py, ClickUp 14yr2e5942j).
// The server refuses admin roles for them (user_management.role_profile_validate).
frappe.ui.form.on("Role Profile", {
	refresh(frm) {
		if (frm.roles_editor || !frm.has_perm("write")) return;
		const role_area = $(frm.fields_dict.roles_html.wrapper);
		frm.roles_editor = new frappe.RoleEditor(role_area, frm);
		frm.roles_editor.show();
	},
});
