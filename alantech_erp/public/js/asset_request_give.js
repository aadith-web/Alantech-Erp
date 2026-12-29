// Give Asset: picks a free asset for an approved request and hands it over (setup/asset_request_issue.py).
// Used by the Asset Request form (asset_request.js) and by "Hand over" on the employee profile. HRMS's
// button makes a new Asset Movement from the request, which only knows the category: its Asset was empty.
(() => {
	if (window.alantech_give_asset) return;

	const API = "alantech_erp.setup.asset_request_issue";
	const HRMS_MOVEMENT = "hrms.hr.doctype.asset_request.asset_request.make_asset_movement";

	window.alantech_give_asset = (request, on_given) => {
		const { name, employee_name, asset_category, company, free, free_count } = request;
		if (!free_count) {
			frappe.msgprint({
				title: __("No Free Asset"),
				indicator: "orange",
				message: __("No asset of {0} is free in {1}. Add one, or take one back from an employee, then try again.", [
					`<b>${frappe.utils.escape_html(asset_category)}</b>`,
					`<b>${frappe.utils.escape_html(company)}</b>`,
				]),
			});
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Give Asset to {0}", [employee_name]),
			fields: [
				{
					fieldname: "asset",
					fieldtype: "Link",
					options: "Asset",
					label: __("Asset to Give"),
					reqd: 1,
					default: free, // the only free one
					only_select: 1,
					get_query: () => ({ query: `${API}.asset_query`, filters: { company, asset_category } }),
					description: __("Free assets of {0}: {1}", [asset_category, free_count]),
				},
			],
			primary_action_label: __("Give Asset"),
			primary_action({ asset }) {
				dialog.disable_primary_action();
				frappe
					.xcall(`${API}.give_asset`, { name, asset })
					.then(() => {
						dialog.hide();
						on_given && on_given();
					})
					.catch(() => dialog.enable_primary_action());
			},
		});
		dialog.show();
	};

	// --- employee profile (HRMS employee_profile.vue, in a shadow root) ---
	function* components(vnode) {
		if (!vnode || typeof vnode !== "object") return;
		if (vnode.component) {
			yield vnode.component;
			yield* components(vnode.component.subTree);
			return;
		}
		if (vnode.suspense) yield* components(vnode.suspense.activeBranch);
		if (Array.isArray(vnode.children)) for (const child of vnode.children) yield* components(child);
	}

	// Its Assets section takes the profile's new lists with "saved", as after its own actions
	async function refresh_profile(employee) {
		for (const host of document.querySelectorAll(".frappe-island")) {
			const root = host.shadowRoot?.querySelector(".frappe-island-root")?._vnode;
			for (const part of components(root)) {
				if (!("asset_categories" in (part.props || {})) || part.props.employee !== employee) continue;
				const data = await frappe.xcall("hrms.hr.page.employee_profile.employee_profile.get_profile", { employee });
				if (data?.private) part.emit("saved", data.private);
				return;
			}
		}
		window.location.reload(); // HRMS changed its page: still show what was given
	}

	const original = frappe.model.open_mapped_doc;
	frappe.model.open_mapped_doc = function (opts) {
		if (opts?.method !== HRMS_MOVEMENT || !opts.source_name || opts.frm) return original.apply(this, arguments);
		return frappe.xcall(`${API}.get_state`, { name: opts.source_name }).then((state) => {
			if (state.request_type !== "Issue") return original.call(this, opts); // a return: its handover
			if (state.done) return frappe.set_route("Form", state.done[0], state.done[1]);
			if (state.can_give) return window.alantech_give_asset(state, () => refresh_profile(state.employee));
			return original.call(this, opts);
		});
	};
})();
