// Connections in the page header, as on Employee Grade (employee_grade.js add_connections): one
// small "Connections" dropdown, each linked doctype with its count, instead of Frappe's Connections
// cards above the fields (or in the side panel: connections_sidebar.js skips these doctypes).
// Picking one opens that list filtered on the document, as Frappe's card does.
//
// The links are Frappe's own (the doctype's dashboard: transactions, fieldnames, internal links),
// counted with the same server method; only the place they are shown changes.
// To give another form the button, add its doctype to DOCTYPES.
(() => {
	const DOCTYPES = new Set([
		"Salary Structure",
		"Attendance",
		"Attendance Request",
		"Shift Request",
		"Shift Type",
		"Leave Allocation",
		"Leave Application",
		"Payroll Period",
	]);
	// read by connections_sidebar.js, which leaves these blocks alone
	frappe.ui.form.at_connections_button = DOCTYPES;

	// HR doctypes hidden from users without an HR or Employee role (setup/hr_access.py)
	const HR_DOCTYPES = new Set((frappe.boot && frappe.boot.alantech_hr_doctypes) || []);

	const label = () => __("Connections");

	function dashboard_data(frm) {
		const dash = frm.dashboard;
		if (!dash) return null;
		if (!dash.data) dash.init_data();
		return dash.data;
	}

	// each linked doctype once, with the field that points at this document (Frappe's form_links
	// template and get_document_link_fieldname)
	function links_of(frm, data) {
		const seen = new Set();
		const links = [];
		(data.transactions || []).forEach((group) =>
			(group.items || []).forEach((dt) => {
				if (seen.has(dt) || HR_DOCTYPES.has(dt) || !frappe.model.can_read(dt)) return;
				seen.add(dt);
				const fieldname =
					(group.fieldnames && group.fieldnames[dt]) ||
					group.fieldname ||
					(data.non_standard_fieldnames && data.non_standard_fieldnames[dt]) ||
					data.fieldname;
				links.push({ dt, fieldname, internal: !!(data.internal_links || {})[dt] });
			})
		);
		return links;
	}

	function open_list(frm, link, found) {
		const names = (found && found.names) || [];
		if (link.internal || names.length) {
			// internal links (a field of this document) and grouped links: by name, as Frappe does
			if (!names.length) {
				frappe.show_alert({ message: __("No {0} linked", [__(link.dt)]), indicator: "orange" });
				return;
			}
			frappe.route_options = { name: ["in", names] };
		} else if (link.fieldname) {
			frappe.route_options = frm.dashboard.get_document_filter(link.dt, link.fieldname);
		}
		frappe.set_route("List", link.dt, "List");
	}

	function paint(frm, links, count) {
		const group = label();
		(frm.__atConnLabels || []).forEach((l) => frm.remove_custom_button(l, group));
		frm.__atConnLabels = [];
		links.forEach((link) => {
			const found = count
				? link.internal
					? (count.internal_links_found || []).find((d) => d.doctype === link.dt)
					: (count.external_links_found || []).find(
							(d) => d.doctype === link.dt && (!d.fieldname || d.fieldname === link.fieldname)
					  )
				: null;
			const text = count ? `${__(link.dt)} (${cint(found && found.count)})` : __(link.dt);
			frm.add_custom_button(text, () => open_list(frm, link, found), group);
			frm.__atConnLabels.push(text);
		});
		// the doctype's reports (Leave Application: Employee Leave Balance), opened as Frappe's card does
		(dashboard_data(frm).reports || []).forEach((reports) =>
			(reports.items || []).forEach((report) => {
				const text = `${__(report)} (${__("Report")})`;
				frm.add_custom_button(text, () => frm.dashboard.open_report($("<a>").attr("data-report", report)), group);
				frm.__atConnLabels.push(text);
			})
		);
	}

	function add_connections(frm) {
		if (frm.is_new() || !frappe.boot.desk_settings?.dashboard) return;
		const data = dashboard_data(frm);
		if (!data || (data.docstatus && frm.doc.docstatus !== data.docstatus)) return;
		const links = links_of(frm, data);
		if (!links.length && !(data.reports || []).length) return;

		const name = frm.doc.name;
		const token = (frm.__atConnToken = (frm.__atConnToken || 0) + 1);
		frm.__atConnLabels = [];
		if (!data.fieldname) {
			frm.__atConnLast = { name, links, count: null };
			return paint(frm, links, null);
		} // Frappe counts nothing on these

		frappe
			.call({
				type: "GET",
				method: data.method || "frappe.desk.notifications.get_open_count",
				args: { doctype: frm.doctype, name, items: links.map((l) => l.dt) },
			})
			.then((r) => {
				// another document or a newer refresh since: its own call paints
				if (frm.__atConnToken !== token || frm.doc.name !== name) return;
				const count = (r.message && r.message.count) || {};
				frm.__atConnLast = { name, links, count };
				paint(frm, links, count);
			});
	}

	// frm.refresh_header() clears the header buttons, and on its own (without a full refresh, as
	// Leave Application does after loading) Frappe fires no form-refresh: put the dropdown back from
	// the last counts, without another server call
	function keep_after_header_refresh(frm) {
		if (frm.__atConnHeader) return;
		frm.__atConnHeader = true;
		const native = frm.refresh_header;
		frm.refresh_header = function () {
			const out = native.apply(this, arguments);
			const last = frm.__atConnLast;
			if (last && last.name === frm.doc.name && DOCTYPES.has(frm.doctype)) {
				try {
					paint(frm, last.links, last.count);
				} catch (error) {
					console.error("connections_button", error);
				}
			}
			return out;
		};
	}

	// Frappe's global form-refresh event (form.js refresh: after the header is cleared, before the
	// form's own refresh handlers): not in the refresh handler chain, so another script's refresh
	// error cannot stop it. The cards themselves are hidden in alantech_desk.css.
	$(document).on("form-refresh", (e, frm) => {
		if (!frm || !DOCTYPES.has(frm.doctype)) return;
		try {
			keep_after_header_refresh(frm);
			add_connections(frm);
		} catch (error) {
			console.error("connections_button", error);
		}
	});
})();
