// Employee Self Service portal (/desk/employee-self-service/...): every list shows the signed-in
// user's own records only, for every role (HR included; HR sees everyone from HR & Payroll).
// The filter is added to what the list sends to the server (get_filters_for_args), so the rows,
// the count and the summary cards above the list (alantech_branding listDesign.js) all agree; it
// is not a filter chip the user can remove. Lists of DocTypes with no employee (HR Policies,
// Announcements) are left as they are. A new record opened in the portal is for the user too.
// `frappe.boot.alantech_employee`: alantech_erp/employee_self_service/boot.py.
(function () {
	const SLUG = "employee-self-service";

	// the portal's Home (page ess-dashboard) and My Team draw their own header: no alantech_branding
	// toolbar on them
	window.AT_PAGE_EXCLUDE = window.AT_PAGE_EXCLUDE || [];
	for (const page of ["ess-dashboard", "my-team"]) {
		if (!window.AT_PAGE_EXCLUDE.includes(page)) window.AT_PAGE_EXCLUDE.push(page);
	}

	// the old landing workspace (bookmarks, /desk/employee-self-service) opens the new Home page
	function toHome() {
		const route = frappe.get_route ? frappe.get_route() : [];
		if (route[0] === "Workspaces" && route[1] === "Employee Self Service") {
			frappe.route_flags.replace_route = true;
			frappe.set_route(`/desk/${SLUG}/ess-dashboard`);
		}
	}
	$(document).on("page-change", toHome);

	function inPortal() {
		return window.location.pathname.startsWith(`/desk/${SLUG}/`);
	}

	function me() {
		return (frappe.boot && frappe.boot.alantech_employee) || "";
	}

	// [doctype, field, "=", employee] for the user's own records, or null: not personal data
	function ownFilter(doctype) {
		if (doctype === "Employee") return ["Employee", "name", "=", me()];
		const meta = frappe.get_meta(doctype);
		if (!meta) return null;
		const field = meta.fields.find((df) => df.fieldname === "employee" && df.fieldtype === "Link");
		if (field) return [doctype, "employee", "=", me()];
		// Training Event: the employee sits in its attendees table
		const table = meta.fields.find((df) => {
			if (df.fieldtype !== "Table") return false;
			const child = frappe.get_meta(df.options);
			return child && child.fields.some((f) => f.fieldname === "employee" && f.options === "Employee");
		});
		return table ? [table.options, "employee", "=", me()] : null;
	}

	// the list's own "employee in [...]" filter, when every employee in it is in the user's team
	function teamFilter(filters, own) {
		const team = (frappe.boot && frappe.boot.alantech_team) || [];
		if (!team.length) return false;
		const f = filters.find((x) => x[0] === own[0] && x[1] === own[1] && x[2] === "in");
		const values = f ? (Array.isArray(f[3]) ? f[3] : String(f[3] || "").split(",")).map((v) => String(v).trim()).filter(Boolean) : [];
		return values.length > 0 && values.every((v) => team.includes(v));
	}

	function patchList() {
		const BaseList = frappe.views && frappe.views.BaseList;
		if (!BaseList) return setTimeout(patchList, 50);
		const original = BaseList.prototype.get_filters_for_args;
		if (original.__altEss) return;
		const patched = function () {
			const filters = original.apply(this, arguments);
			if (!inPortal() || !this.doctype) return filters;
			const own = ownFilter(this.doctype);
			if (!own) return filters;
			// a list opened from My Team, filtered to the manager's team, stays a team list
			// (frappe.boot.alantech_team: employee_self_service/team_dashboard.py)
			if (teamFilter(filters, own)) return filters;
			// a user without an Employee sees nothing rather than everybody
			if (!own[3]) own[3] = "__no_employee__";
			return [...filters.filter((f) => !(f[0] === own[0] && f[1] === own[1])), own];
		};
		patched.__altEss = true;
		BaseList.prototype.get_filters_for_args = patched;
	}

	patchList();

	$(document).on("form-refresh", (e, frm) => {
		if (!frm || !frm.is_new() || !inPortal() || !me()) return;
		if (frm.fields_dict.employee && !frm.doc.employee && frm.doc.doctype !== "Employee") {
			frm.set_value("employee", me());
		}
	});
})();
