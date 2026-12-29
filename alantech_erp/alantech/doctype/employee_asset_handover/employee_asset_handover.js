// Employee Asset Handover: Issue assets to an employee or receive them back.
// The Asset Movement (and Asset Repair for damaged returns) is created on submit by the server.

frappe.ui.form.on("Employee Asset Handover", {
	setup(frm) {
		if (alt_self_service()) alt_self_service_fields();
		// created by this document and cancelled/removed by it, so skip the "cancel all linked" prompt
		frm.ignore_doctypes_on_cancel_all = ["Asset Movement", "Asset Repair", "Asset Salary Deduction"];

		// Issue: Active employees only (the server also refuses a relieved one); Receipt: anyone who
		// may still hold assets, Left included (ClickUp 14yr2e595dm)
		frm.set_query("employee", () => ({
			filters: frm.doc.transaction_type === "Issue" ? { status: "Active" } : { status: ["!=", "Inactive"] },
		}));
		frm.set_query("return_location", "items", () => ({
			query: "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.location_query",
		}));
		frm.set_query("asset", "items", () => ({
			query: "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.asset_query",
			filters: {
				transaction_type: frm.doc.transaction_type,
				employee: frm.doc.employee,
				company: frm.doc.company,
			},
		}));
	},

	refresh(frm) {
		alt_handover_employee_code(frm);
		if (alt_self_service()) {
			// employees only return assets; HR issues them. An Issue draft saved earlier can still be
			// changed to a Receipt
			if (frm.is_new() && frm.doc.transaction_type !== "Receipt") frm.set_value("transaction_type", "Receipt");
			frm.set_df_property("transaction_type", "read_only", frm.is_new() || frm.doc.transaction_type === "Receipt" ? 1 : 0);
			if (frm.is_new() && !frm.doc.employee) frm.set_value("employee", frappe.boot.alantech_employee);
			frm.set_df_property("employee", "read_only", 1);
			frm.toggle_display(["inspection_section", "inspection_required"], false);
			if (frm.doc.docstatus === 0) frm.set_intro(__("Save this as a draft. HR checks and submits it."), "blue");
		}
		// the server refuses a handover with no asset: listed in the "Required" banner, while the
		// table itself stays not mandatory (no red border on a new form, ClickUp 14yr2e58jwx)
		frm.set_df_property("items", "alt_banner_reqd", 1);
		alt_handover_columns(frm);
		alt_total_assets(frm);
		// never on the form: Total Quantity under the table is enough; still set and saved (list column)
		frm.toggle_display("total_assets", false);
		// each View button only for those who may open what it shows: not employees on their own handover
		if (frm.doc.docstatus === 1 && frm.doc.asset_movement && frappe.model.can_read("Asset Movement")) {
			frm.add_custom_button(__("Asset Movement"), () => frappe.set_route("Form", "Asset Movement", frm.doc.asset_movement), __("View"));
		}
		if ((frm.doc.items || []).some((r) => r.asset_salary_deduction) && frappe.model.can_read("Asset Salary Deduction")) {
			frm.add_custom_button(__("Salary Deductions"), () => frappe.set_route("List", "Asset Salary Deduction", { employee_asset_handover: frm.doc.name }), __("View"));
		}
		if (!frm.is_new() && frappe.model.can_read("Asset Repair")) {
			frm.add_custom_button(__("Asset Repairs"), () => frappe.set_route("List", "Asset Repair", { alt_responsible_employee: frm.doc.employee }), __("View"));
		}
	},

	// The table starts empty, also for a Receipt opened from Employee > Return Assets: HR adds the
	// assets with Add Asset or Get Assets Held by Employee (drawer cards, user request
	// 2026-12-08; it used to fill itself)
	transaction_type(frm) {
		alt_handover_columns(frm);
		// the asset list depends on the type, so start over
		frm.clear_table("items");
		frm.refresh_field("items");
		alt_total_assets(frm);
	},

	employee(frm) {
		frm.clear_table("items");
		frm.refresh_field("items");
		alt_total_assets(frm);
	},

	items_remove(frm) {
		alt_total_assets(frm);
	},

	validate(frm) {
		// drop rows left without an asset (e.g. the first empty row) before the mandatory check;
		// with no asset at all the server says "Add at least one asset in the Assets table."
		const empty = (frm.doc.items || []).filter((r) => !r.asset);
		if (!empty.length) return;
		empty.forEach((r) => frappe.model.clear_doc(r.doctype, r.name));
		frm.doc.items = (frm.doc.items || []).filter((r) => r.asset);
		frm.doc.items.forEach((r, i) => (r.idx = i + 1));
		frm.refresh_field("items");
	},

	inspection_required(frm) {
		alt_handover_columns(frm);
		if (frm.doc.inspection_required) {
			if (!frm.doc.inspected_by) frm.set_value("inspected_by", frappe.session.user);
			if (!frm.doc.inspection_date) frm.set_value("inspection_date", frappe.datetime.get_today());
		}
		frm.refresh_field("items");
	},

	get_assets_held(frm) {
		if (!frm.doc.employee) return;
		// picking the Employee fills the table already, and a click on Get Assets Held by Employee
		// right after (or a second trigger) must not show "n asset(s) held by ..." twice
		// (ClickUp 14yr2e58t39): one fetch at a time per employee, and the same message only once
		const key = frm.doc.employee;
		if (frm.__alt_assets_held_pending === key) return;
		frm.__alt_assets_held_pending = key;
		frappe
			.call({
				method: "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.get_employee_assets",
				args: { employee: frm.doc.employee },
			})
			.then(({ message: assets = [] }) => {
				frm.clear_table("items");
				assets.forEach((a) =>
					frm.add_child("items", {
						asset: a.asset, asset_name: a.asset_name, current_location: a.location,
						return_location: a.location,
						warranty: a.warranty, warranty_expiry_date: a.warranty_expiry_date,
						qty: a.qty || 1, available_qty: a.qty || 1, condition: "Good",
					})
				);
				frm.refresh_field("items");
				alt_total_assets(frm);
				// units, not rows: 1 single asset + 2 of a grouped asset are 3 assets (ClickUp 14yr2e58t39)
				const units = assets.reduce((sum, a) => sum + (cint(a.qty) || 1), 0);
				const message = assets.length
					? __("{0} asset(s) held by {1}", [units, frm.doc.employee_name || frm.doc.employee])
					: __("{0} holds no assets", [frm.doc.employee_name || frm.doc.employee]);
				const last = frm.__alt_assets_held_alert;
				if (last && last.message === message && Date.now() - last.at < ALT_ALERT_SECONDS * 1000) return;
				frm.__alt_assets_held_alert = { message, at: Date.now() };
				frappe.show_alert({ message, indicator: assets.length ? "blue" : "green" }, ALT_ALERT_SECONDS);
			})
			.always(() => {
				if (frm.__alt_assets_held_pending === key) frm.__alt_assets_held_pending = null;
			});
	},
});

// A read-only Employee shows the employee code only (HR-EMP-00074), not "code: name": the name has its
// own field, Employee Name. alantech_branding (linkName.js) also puts the name below the link when it runs
// before Employee Name is fetched (first open of a new form); that line is hidden here.
function alt_handover_employee_code(frm) {
	const control = frm.get_field("employee");
	if (!control.__alt_code_only) {
		control.__alt_code_only = true;
		frappe.dom.set_style(
			".alt-code-only .at-link-name { display: none !important; }",
			"alt-code-only-style",
		);
		control.$wrapper.addClass("alt-code-only");
		const set_disp_area = control.set_disp_area;
		control.set_disp_area = function (...args) {
			set_disp_area.apply(this, args);
			if (!this.disp_area || !frm.doc.employee) return;
			const link = $(this.disp_area).find("a");
			(link.length ? link : $(this.disp_area)).text(frm.doc.employee);
		};
	}
	frm.refresh_field("employee");
}

// An employee adding their own handover: they save a draft, HR submits it. The server enforces the same
// (restrict_self_service, has_permission); this only hides what is HR's.
function alt_self_service() {
	return !frappe.model.can_submit("Employee Asset Handover");
}

function alt_self_service_fields() {
	const field = (name) => frappe.meta.get_docfield("Employee Asset Handover Item", name) || {};
	["recover_from_salary", "deduction_amount"].forEach((name) => (field(name).hidden = 1));
	// filled by Add Asset; employees cannot search Asset or Location
	["asset", "return_location"].forEach((name) => (field(name).read_only = 1));
}

// Assets table columns that only apply to some handovers are shown only then, so the table never
// shows empty columns that cannot be edited: Return To Location on a Receipt; Damage Details while a
// row is Damaged (Condition, Good / Damaged, is always shown: ClickUp 14yr2e58jx0); Asset Repair once
// one was created (on submit of a Receipt with a Damaged asset).
function alt_handover_columns(frm) {
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	if (!grid) return;
	const repairs = (frm.doc.items || []).some((r) => r.asset_repair);
	const receipt = frm.doc.transaction_type === "Receipt";
	const damaged = (frm.doc.items || []).some((r) => r.condition === "Damaged");
	const wanted = { return_location: receipt, issue_description: damaged, asset_repair: repairs };
	const field = (name) => grid.docfields.find((d) => d.fieldname === name);
	const changed = Object.entries(wanted).filter(([name, show]) => !!field(name) && !field(name).hidden !== show);
	if (!changed.length) return;
	// reset_grid() rebuilds the rows: an open row form would go without hide_form(), leaving the page
	// frozen (dark overlay, Save blocked). Close it first; the condition handler opens it again.
	const open_form = frappe.ui.form.get_open_grid_form && frappe.ui.form.get_open_grid_form();
	if (open_form && open_form.grid === grid) open_form.hide_form();
	changed.forEach(([name, show]) => {
		field(name).hidden = show ? 0 : 1; // the grid's own copy (update_docfield_property skips it before the rows exist)
		grid.update_docfield_property(name, "hidden", show ? 0 : 1);
	});
	grid.reset_grid();
}

// A new handover starts with an empty Assets table (new records open in the drawer, where it shows
// "No assets added yet"); assets are added with Add Asset, or Get Assets Held for a Receipt.
// This replaces the first empty row of ClickUp 14yr2e58jwx.
(frappe.ui.form.alt_table_pickers ||= {})["Employee Asset Handover Item"] = {
	label: __("Add Asset"),
	hide_line_items: true,
	hide_more: true, // Add Asset above the cards does the same
	total_label: __("Total Assets (Sum of Qty)"),
	noun: __("assets"),
	empty(frm) {
		const add = `<b>${__("Add Asset")}</b>`;
		if (frm.doc.transaction_type === "Receipt" && frm.doc.employee) {
			return __("Use {0} to pick from inventory or fetch assets held by {1}.", [add, `<b>${frappe.utils.escape_html(frm.doc.employee)}</b>`]);
		}
		return __("Use {0} to pick from inventory.", [add]);
	},
	pick: (frm) => alt_pick_assets(frm),
};

// Add Asset: every asset that can go on this handover (free ones for an Issue, the
// employee's for a Receipt) with search, Asset Category and Location filters; the ticked ones become
// rows, filled the way picking the Asset on a row fills it.
function alt_pick_assets(frm) {
	const receipt = frm.doc.transaction_type === "Receipt";
	if (receipt && !frm.doc.employee) {
		frappe.msgprint({ title: __("Select Employee"), message: __("Select the Employee first: a Receipt lists the assets the employee holds."), indicator: "orange" });
		return;
	}
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const added = new Set((frm.doc.items || []).map((r) => r.asset).filter(Boolean));
	const picked = new Set();
	let assets = [];
	const d = new frappe.ui.Dialog({
		title: __("Select Assets"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "body" }],
		primary_action_label: __("Add Selected Assets"),
		primary_action: () => {
			const rows = assets.filter((a) => picked.has(a.asset));
			if (!rows.length) {
				frappe.show_alert({ message: __("Tick at least one asset."), indicator: "orange" });
				return;
			}
			alt_add_assets(frm, rows);
			d.hide();
		},
		secondary_action_label: __("Cancel"),
		secondary_action: () => d.hide(),
	});
	d.$wrapper.addClass("alt-pick");
	const $body = $(d.fields_dict.body.wrapper).html(`
		<div class="alt-pick__filters">
			<div><label>${__("Search Asset")}</label><input type="text" class="form-control" data-f="txt" placeholder="${esc(__("Name or ID..."))}"></div>
			<div><label>${__("Asset Category")}</label><select class="form-control" data-f="category"></select></div>
			<div><label>${__("Location")}</label><select class="form-control" data-f="location"></select></div>
		</div>
		<div class="alt-pick__list"><div class="alt-pick__empty">${__("Loading...")}</div></div>`);
	const $count = $('<span class="alt-pick__count"></span>').prependTo(d.$wrapper.find(".modal-footer"));
	const count = () => $count.text(__("{0} new asset(s) selected", [picked.size]));
	count();
	const options = (values, all) =>
		[`<option value="">${esc(all)}</option>`, ...[...new Set(values.filter(Boolean))].sort().map((v) => `<option value="${esc(v)}">${esc(v)}</option>`)].join("");

	const render = () => {
		const txt = ($body.find('[data-f="txt"]').val() || "").trim().toLowerCase();
		const category = $body.find('[data-f="category"]').val();
		const location = $body.find('[data-f="location"]').val();
		const shown = assets.filter((a) =>
			(!txt || [a.asset, a.asset_name, a.item_name].some((v) => (v || "").toLowerCase().includes(txt))) &&
			(!category || a.asset_category === category) &&
			(!location || a.location === location));
		$body.find(".alt-pick__list").html(shown.length
			? shown.map((a) => {
				const is_added = added.has(a.asset);
				const sub = [a.asset_category, a.location, a.item_name].filter(Boolean).map(esc).join(" • ");
				return `<label class="alt-pick__row${is_added ? " is-added" : ""}">
					<input type="checkbox" data-asset="${esc(a.asset)}" ${is_added || picked.has(a.asset) ? "checked" : ""} ${is_added ? "disabled" : ""}>
					<div class="alt-pick__main">
						<div><span class="alt-pick__name">${esc(a.asset_name || a.asset)}</span><span class="alt-pick__id">${esc(a.asset)}</span></div>
						${sub ? `<div class="alt-pick__sub">${sub}</div>` : ""}
					</div>
					<span class="alt-pick__avail">${is_added ? __("Added") : `${receipt ? __("Held") : __("Avail")}: ${cint(a.qty)}`}</span>
				</label>`;
			}).join("")
			: `<div class="alt-pick__empty">${assets.length ? __("No asset matches the filters.") : receipt
				? __("{0} holds no assets.", [esc(frm.doc.employee_name || frm.doc.employee)])
				: __("No asset is available to issue.")}</div>`);
	};
	$body.on("input change", "[data-f]", frappe.utils.debounce(render, 120));
	$body.on("change", "input[data-asset]", function () {
		this.checked ? picked.add(this.dataset.asset) : picked.delete(this.dataset.asset);
		count();
	});
	d.show();
	frappe
		.xcall(`${ALT_HANDOVER}.get_pickable_assets`, {
			transaction_type: frm.doc.transaction_type,
			employee: frm.doc.employee || null,
			company: frm.doc.company || null,
		})
		.then((list) => {
			assets = list || [];
			$body.find('[data-f="category"]').html(options(assets.map((a) => a.asset_category), __("All Categories")));
			$body.find('[data-f="location"]').html(options(assets.map((a) => a.location), __("All Locations")));
			render();
			$body.find('[data-f="txt"]').trigger("focus");
		});
}

function alt_add_assets(frm, assets) {
	const receipt = frm.doc.transaction_type === "Receipt";
	// rows left without an asset are filled first
	const blanks = (frm.doc.items || []).filter((r) => !r.asset);
	assets.forEach((a) => {
		const values = {
			asset: a.asset, asset_name: a.asset_name, current_location: a.location,
			return_location: receipt ? a.location : null,
			available_qty: a.qty, warranty: a.warranty, warranty_expiry_date: a.warranty_expiry_date,
			// Receipt: everything the employee holds; Issue: 1 to start with
			qty: receipt ? a.qty || 1 : 1, condition: "Good",
		};
		const blank = blanks.shift();
		if (blank) Object.assign(blank, values);
		else frm.add_child("items", values);
	});
	frm.refresh_field("items");
	frm.dirty();
	alt_total_assets(frm);
	const expired = assets.filter((a) => a.warranty_expired && !receipt);
	if (expired.length) {
		frappe.show_alert({
			message: __("Warranty expired: {0}", [expired.map((a) => `${a.asset} (${frappe.datetime.str_to_user(a.warranty_expiry_date)})`).join(", ")]),
			indicator: "orange",
		}, 8);
	}
	frappe.show_alert({ message: __("{0} asset(s) added", [assets.length]), indicator: "green" });
}

// Total Assets = number of assets in the table, kept up to date while editing (ClickUp 14yr2e58jwz)
function alt_total_assets(frm) {
	if (frm.doc.docstatus !== 0) return;
	const total = (frm.doc.items || []).filter((r) => r.asset).length;
	if (cint(frm.doc.total_assets) !== total) frm.set_value("total_assets", total);
}

const ALT_HANDOVER = "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover";
// how long the "n asset(s) held by ..." alert stays; the same message is not repeated meanwhile
const ALT_ALERT_SECONDS = 7;

// Warranty Expiry in red once it has passed (ClickUp 14yr2e58k7e)
frappe.ui.form.on("Employee Asset Handover", {
	setup() {
		const df = frappe.meta.get_docfield("Employee Asset Handover Item", "warranty_expiry_date");
		if (!df) return;
		df.formatter = (value) => {
			if (!value) return "";
			const text = frappe.datetime.str_to_user(value);
			return value < frappe.datetime.get_today()
				? `<span class="text-danger" title="${__("Warranty expired")}">${text} (${__("Expired")})</span>`
				: text;
		};
	},
});

frappe.ui.form.on("Employee Asset Handover Item", {
	// details as soon as the asset is picked, not only after Save (ClickUp 14yr2e58az7 / 14yr2e58hbm)
	asset(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.asset) {
			// Quantity and Condition stay blank (and read-only) until an asset is picked (ClickUp 14yr2e58p0u)
			["asset_name", "current_location", "return_location", "available_qty", "warranty", "warranty_expiry_date",
				"qty", "condition", "issue_description"].forEach((f) => frappe.model.set_value(cdt, cdn, f, null));
			alt_handover_columns(frm);
			alt_total_assets(frm);
			return;
		}
		frappe
			.xcall(`${ALT_HANDOVER}.get_asset_details`, {
				asset: row.asset,
				transaction_type: frm.doc.transaction_type,
				employee: frm.doc.employee || null,
			})
			.then((d) => {
				if (!d || locals[cdt][cdn].asset !== row.asset) return;
				frappe.model.set_value(cdt, cdn, {
					asset_name: d.asset_name,
					current_location: d.current_location,
					// Receipt: back to where the asset is recorded, changeable per row (ClickUp 14yr2e58hwg)
					return_location: frm.doc.transaction_type === "Receipt" ? d.current_location : null,
					available_qty: d.available_qty,
					warranty: d.warranty,
					warranty_expiry_date: d.warranty_expiry_date,
					// Receipt: everything the employee holds; Issue: 1 to start with
					qty: frm.doc.transaction_type === "Receipt" ? d.available_qty || 1 : 1,
					// Good to start with; HR changes it to Damaged when needed
					condition: locals[cdt][cdn].condition || "Good",
				});
				if (d.warranty_expired && frm.doc.transaction_type === "Issue") {
					frappe.show_alert({
						message: __("Row {0}: the warranty of asset {1} expired on {2}.", [
							row.idx, row.asset, frappe.datetime.str_to_user(d.warranty_expiry_date)]),
						indicator: "orange",
					}, 8);
				}
			});
	},

	qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.asset || row.available_qty == null) return;
		if (cint(row.qty) > cint(row.available_qty)) {
			frappe.msgprint({
				title: __("Quantity Not Available"),
				indicator: "orange",
				message: frm.doc.transaction_type === "Receipt"
					? __("Row {0}: {1} holds only {2} of asset {3}.", [row.idx, frm.doc.employee_name || frm.doc.employee, row.available_qty, row.asset])
					: __("Row {0}: only {1} of asset {2} available.", [row.idx, row.available_qty, row.asset]),
			});
			frappe.model.set_value(cdt, cdn, "qty", cint(row.available_qty) || 1);
		} else if (cint(row.qty) < 1) {
			frappe.model.set_value(cdt, cdn, "qty", 1);
		}
		alt_deduction_amount(frm, cdt, cdn, true);
	},

	recover_from_salary(frm, cdt, cdn) {
		alt_deduction_amount(frm, cdt, cdn, false);
	},

	condition(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.condition !== "Damaged") frappe.model.set_value(cdt, cdn, "issue_description", "");
		alt_handover_columns(frm); // Damage Details column only while a row is Damaged
		// Receipt: Recover From Salary is ticked for a Damaged asset, untick for anything else (ClickUp 14yr2e58x82)
		const damaged_return = row.condition === "Damaged" && frm.doc.transaction_type === "Receipt";
		if (cint(row.recover_from_salary) !== (damaged_return ? 1 : 0)) {
			frappe.model.set_value(cdt, cdn, "recover_from_salary", damaged_return ? 1 : 0);
		}
		if (!damaged_return && flt(row.deduction_amount)) frappe.model.set_value(cdt, cdn, "deduction_amount", 0);
		alt_deduction_amount(frm, cdt, cdn, false);
		// open the row form for the Damage Details. toggle_view does nothing when the row form is open
		// already; show_form() would freeze the page a second time (frappe.dom.freeze counts), and
		// closing the row form then left the dark overlay and blocked Save
		if (row.condition === "Damaged") frm.fields_dict.items.grid.grid_rows_by_docname[cdn]?.toggle_view(true);
	},
});

// Deduction Amount = the asset's value after depreciation (per unit x Quantity for a grouped asset),
// filled when Recover From Salary is ticked on a Damaged return; HR can change it (ClickUp 14yr2e58x82).
// refresh: the Quantity changed, so the value changes with it.
function alt_deduction_amount(frm, cdt, cdn, refresh) {
	if (alt_self_service()) return; // the server fills it for HR
	const row = locals[cdt][cdn];
	if (!row.asset || !cint(row.recover_from_salary) || row.condition !== "Damaged" || frm.doc.transaction_type !== "Receipt") return;
	if (!refresh && flt(row.deduction_amount) > 0) return;
	frappe
		.xcall("alantech_erp.alantech.doctype.asset_salary_deduction.asset_salary_deduction.get_asset_details", {
			asset: row.asset, qty: row.qty || 1,
		})
		.then((d) => {
			if (d && locals[cdt][cdn] && locals[cdt][cdn].asset === row.asset) frappe.model.set_value(cdt, cdn, "deduction_amount", d.asset_value);
		});
}

// Assets table: row details view, row editor and totals (public/js/grid_row_views.js)
(frappe.ui.form.alt_row_views ||= {})["Employee Asset Handover Item"] = {
	badge: "condition",
	badge_colors: { Good: "green", Damaged: "red" },
	sections: {
		damage_section: { icon: "shield", edit_icon: "alert", edit_hint: __("Required when Condition is Damaged") },
	},
	totals: [
		{
			label: __("Salary Recovery"),
			fieldtype: "Currency",
			tone: "red",
			// only a Receipt recovers from salary (the server clears the flag on an Issue)
			value: (rows, frm) =>
				rows
					.filter((r) => frm.doc.transaction_type === "Receipt" && r.condition === "Damaged" && cint(r.recover_from_salary))
					.reduce((sum, r) => sum + flt(r.deduction_amount), 0),
		},
	],
};
