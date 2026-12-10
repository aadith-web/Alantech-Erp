// "Update Profile" in the Employee Self Service sidebar: opens the signed-in user's own Employee
// record (or their User settings when no Employee points to them). The page itself is replaced in
// the history, so Back does not bounce through it again.
frappe.pages["my-profile"].on_page_show = function () {
	const open = (doctype, name) => {
		frappe.route_flags.replace_route = true;
		frappe.set_route("Form", doctype, name);
	};
	const employee = frappe.boot.alantech_employee;
	if (employee) return open("Employee", employee);
	frappe.db.get_value("Employee", { user_id: frappe.session.user }, "name").then((r) => {
		const name = r && r.message && r.message.name;
		name ? open("Employee", name) : open("User", frappe.session.user);
	});
};
