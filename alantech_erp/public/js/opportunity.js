// Deal (Opportunity): made from the Customer; its Estimation and Quotation are made here (sales/deal_flow.py).
// Its amount and Sales Stage follow the quotation; the Estimation belongs to the Customer.
// No Prospect flow (alantech_erp/sales/prospect.py).

// Alantech sales stages, in pipeline order (alantech_erp/sales/__init__.py SALES_STAGES)
const ALT_SALES_STAGES = [
	"Qualification",
	"Revised required",
	"Identify Decision Makers",
	"Proposal/Price Quote",
	"Negotiation/Review",
	"Closed Won",
	"Closed Lost",
	"Closed-Lost to Competition",
	"Cancelled",
];
const ALT_LOST_STAGES = ["Closed Lost", "Closed-Lost to Competition", "Cancelled"];

// Stage path across the top of the Deal (like Zoho): Start and Closing dates above, and the stages as arrows
// (the current one highlighted, scrollable with the arrows at each end).
function show_stage_bar(frm) {
	frm.$wrapper.find(".alt-stage-bar").remove();
	const current = frm.doc.sales_stage;
	const steps = ALT_SALES_STAGES; // every stage, the lost ones at the end
	const index = steps.indexOf(current);

	const arrow = (i) => {
		const current_step = i === index;
		const lost_step = ALT_LOST_STAGES.includes(steps[i]);
		const style = current_step
			? "background:#eef2ff;color:#4338ca;border-color:#6366f1;font-weight:600"
			: lost_step
				? "background:#fde2e2;color:#b42318;border-color:#fca5a5"
				: "background:#ffffff;color:#374151;border-color:#d1d5db";
		return (
			`<div class="alt-stage" data-stage="${frappe.utils.escape_html(steps[i])}" style="flex:0 0 auto;` +
			`min-width:150px;padding:10px 26px;font-size:12px;text-align:center;white-space:nowrap;border:1px solid;` +
			`${style};cursor:pointer;clip-path:polygon(0 0,calc(100% - 14px) 0,100% 50%,calc(100% - 14px) 100%,0 100%,14px 50%);` +
			`margin-left:${i ? "-1px" : "0"}">${frappe.utils.escape_html(__(steps[i]))}</div>`
		);
	};
	const path_html = steps.map((_, i) => arrow(i)).join("");

	const start = frm.doc.creation ? frappe.datetime.str_to_user(frm.doc.creation.split(" ")[0]) : "";
	const closing = frm.doc.expected_closing ? frappe.datetime.str_to_user(frm.doc.expected_closing) : "";
	const html = `<div class="alt-stage-bar" style="padding:10px 4px 4px">
		<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px">
			<div style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em">${__("Start")}<br>
				<span style="font-size:13px;color:#111827;text-transform:none">${frappe.utils.escape_html(start)}</span></div>
			<div style="font-size:11px;color:#6b7280;text-align:right;text-transform:uppercase;letter-spacing:.04em">${__("Closing")}<br>
				<span style="font-size:13px;color:#111827;text-transform:none">&#9201; ${frappe.utils.escape_html(closing)}</span></div>
		</div>
		<div style="display:flex;align-items:center;gap:8px">
			<span style="color:#9ca3af;font-size:18px;padding:0 4px">&lsaquo;</span>
			<div style="flex:1 1 auto;display:flex;overflow-x:auto;padding:4px 2px">${path_html}</div>
			<span style="color:#9ca3af;font-size:18px;padding:0 4px">&rsaquo;</span>
		</div>
	</div>`;
	// above the fields (the Dashboard tab would hide it)
	const layout = frm.$wrapper.find(".form-layout").first();
	if (!layout.length) return;
	layout.before(html);
	// click a stage: it becomes the Deal's Sales Stage and the Deal is saved (probability follows the stage)
	frm.$wrapper.find(".alt-stage-bar .alt-stage").on("click", function () {
		const stage = $(this).data("stage");
		if (!stage || stage === frm.doc.sales_stage) return;
		if (ALT_LOST_STAGES.includes(stage)) ask_lost(frm, stage);
		else move_to_stage(frm, stage);
	});
	// bring the current stage into view in the scrolling path
	const path_box = frm.$wrapper.find(".alt-stage-bar .alt-stage").first().parent()[0];
	const current_el = frm.$wrapper.find(`.alt-stage-bar .alt-stage[data-stage="${CSS.escape(current || "")}"]`)[0];
	if (path_box && current_el) path_box.scrollLeft = current_el.offsetLeft - path_box.clientWidth / 2;
}

function move_to_stage(frm, stage, values = {}) {
	return stage_defaults(stage).then((d) => {
		values.sales_stage = stage;
		if (d.probability !== null && d.probability !== undefined) values.probability = flt(d.probability);
		if (d.status) values.status = d.status; // the Deal's status follows its stage
		frm._alt_stage_asked = stage;
		// refused by the server (e.g. an active quotation): the Deal shows its saved stage again
		return frm.set_value(values).then(() => frm.save(undefined, undefined, undefined, () => frm.reload_doc()));
	});
}

// The one popup for a lost stage: why the Deal is lost (none of it mandatory), then the stage is saved. Closing it
// leaves the Deal as it was; `cancelled` puts the stage back when it was picked in the Sales Stage field.
function ask_lost(frm, stage, cancelled) {
	let moved = false;
	const dialog = new frappe.ui.Dialog({
		title: __("Move to {0}", [__(stage)]),
		fields: [
			{ fieldtype: "Small Text", fieldname: "detailed_reason", label: __("Detailed Reason") },
			{ fieldtype: "Table MultiSelect", fieldname: "lost_reason", label: __("Lost Reasons"), options: "Opportunity Lost Reason Detail" },
			{ fieldtype: "Table MultiSelect", fieldname: "competitors", label: __("Competitors"), options: "Competitor Detail" },
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			moved = true;
			dialog.hide();
			move_to_stage(frm, stage, {
				lost_reasons: (values.lost_reason || []).map((row) => ({ lost_reason: row.lost_reason })),
				competitors: (values.competitors || []).map((row) => ({ competitor: row.competitor })),
				order_lost_reason: values.detailed_reason || "",
			});
		},
	});
	dialog.onhide = () => !moved && cancelled && cancelled();
	dialog.show();
}

// Stage probability / category as set in CRM Settings > Deal Stages (falls back to the Sales Stage)
function stage_defaults(stage) {
	return frappe.xcall("alantech_erp.sales.forecast.stage_defaults_for_form", { stage });
}

// Create > Estimation / Quotation: while the Deal has none, or its quotation was lost or cancelled. What is there
// already is under View.
function show_create_buttons(frm) {
	const FLOW = "alantech_erp.sales.deal_flow";
	const name = frm.doc.name;
	const make = (method) => () => {
		if (frm.is_dirty()) return frappe.show_alert({ message: __("Save the Deal first"), indicator: "orange" });
		frappe.model.open_mapped_doc({ method: `${FLOW}.${method}`, frm });
	};
	const create = { Quotation: make("make_quotation"), Estimation: make("make_estimation") };
	let state = {};
	// the + in Connections follows the same rule
	frm.make_methods = { ...frm.make_methods, ...create };
	frm.can_make_methods = { ...frm.can_make_methods, Quotation: () => !!state.can_quote, Estimation: () => !!state.can_estimate };
	frappe.xcall(`${FLOW}.deal_state`, { deal: name }).then((r) => {
		if (frm.doc.name !== name) return;
		state = r;
		const add = (doctype) => {
			if (!frappe.model.can_create(doctype)) return;
			const $item = frm.add_custom_button(__(doctype), create[doctype], __("Create"));
			$item && $item.prependTo($item.parent());
		};
		if (r.can_quote) add("Quotation");
		if (r.can_estimate) add("Estimation"); // first in the menu
		for (const [doctype, doc] of [["Estimation", r.estimation], ["Quotation", r.quotation]]) {
			if (doc && frappe.model.can_read(doctype)) {
				frm.add_custom_button(__(doctype), () => frappe.set_route("Form", doctype, doc), __("View"));
			}
		}
	});
}

// View > Sales Stage. What the two fields mean is their help text (setup/crm_field_help.py)
function show_stage_links(frm) {
	const stage = frm.doc.sales_stage;
	if (frm.page && stage) {
		frm.add_custom_button(__("Sales Stage"), () => frappe.set_route("Form", "Sales Stage", stage), __("View"));
	}
}

// "Verify Details" before a Deal is marked Closed: its Won Amount and Won Date. Cancel puts the category back.
function verify_won(frm, previous) {
	let saved = false;
	const dialog = new frappe.ui.Dialog({
		title: __("Verify Details"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__("Since the Forecast Category is Closed, verify the following details.")}</p>`,
			},
			{
				fieldtype: "Currency",
				fieldname: "won_amount",
				label: __("Amount"),
				default: frm.doc.base_opportunity_amount,
				reqd: 1,
			},
			{
				fieldtype: "Date",
				fieldname: "won_date",
				label: __("Closing Date"),
				default: frappe.datetime.get_today(),
				reqd: 1,
			},
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			saved = true;
			dialog.hide();
			frm.set_value({ alt_won_amount: values.won_amount, alt_won_date: values.won_date });
			frm.save();
		},
		onhide() {
			if (!saved) frm.set_value("alt_forecast_category", previous || null);
		},
	});
	dialog.show();
}

// Open the Sales Stage in the desk instead of a full page load
$(document).on("click", ".alt-stage-link", function (e) {
	e.preventDefault();
	frappe.set_route("Form", "Sales Stage", $(this).data("stage"));
});

const expected_turnover = (doc) => flt((flt(doc.opportunity_amount) * flt(doc.probability)) / 100, 2);

// A typed Expected Turnover is kept while it may be typed (setup/zoho_deal.py expected_is_open)
function show_expected(frm) {
	if (!frm.fields_dict.alt_expected_revenue) return;
	if (!frm.doc.alt_quotation && frm._alt_expected_typed) return;
	frm.set_value("alt_expected_revenue", expected_turnover(frm.doc));
}

function note_expected(frm) {
	frm._alt_expected_typed = flt(frm.doc.alt_expected_revenue, 2) !== expected_turnover(frm.doc);
}

// ERPNext opens "Set as Lost" when the status becomes Lost and stops the save with "Lost Reasons are required" (and
// opens it once more). Not when the Sales Stage made it Lost: ask_lost has asked already, and "Revised required" is
// lost only until the revised quotation moves on (Zoho's mapping). They stay for a Status set to Lost by hand.
(() => {
	const handlers = frappe.ui.form.handlers.Opportunity || {};
	const by_stage = ["Revised required", ...ALT_LOST_STAGES];
	for (const event of ["status", "validate"]) {
		handlers[event] = (handlers[event] || []).map((handler) => {
			if (handler.alt_skips_stage) return handler;
			const wrapped = function (frm, ...args) {
				if (frm.doc.status === "Lost" && by_stage.includes(frm.doc.sales_stage)) return;
				return handler.call(this, frm, ...args);
			};
			wrapped.alt_skips_stage = true;
			return wrapped;
		});
	}
})();

frappe.ui.form.on("Opportunity", {
	setup(frm) {
		frm.set_query("opportunity_from", () => ({ filters: { name: ["in", ["Customer", "Lead"]] } }));
		frm.set_query("sales_stage", () => ({ filters: { name: ["in", ALT_SALES_STAGES] } }));
	},

	// Like Zoho: picking a Sales Stage sets the Probability to that stage's default at once (the server does the
	// same on save, sales/forecast.py opportunity_validate). The user can still change the Probability after it.
	sales_stage(frm) {
		const stage = frm.doc.sales_stage;
		if (!stage) return;
		const before = frm._alt_saved_stage;
		if (ALT_LOST_STAGES.includes(stage) && !frm.is_new() && ![before, frm._alt_stage_asked].includes(stage)) {
			ask_lost(frm, stage, () => frm.set_value("sales_stage", before));
			return;
		}
		stage_defaults(stage).then((d) => {
			if (frm.doc.sales_stage !== stage) return; // changed again while loading
			if (d.probability !== null && d.probability !== undefined) frm.set_value("probability", flt(d.probability));
			if (d.status) frm.set_value("status", d.status); // the Deal's status follows its stage
		});
	},

	// Setting the Forecast Category to Closed by hand wins the Deal: ask for the Won Amount and Won Date first,
	// as Zoho does when the stage becomes Closed Won (sales/forecast.py _set_won fills them when saved).
	alt_forecast_category(frm) {
		if (frm.doc.alt_forecast_category !== "Closed" || frm.doc.alt_won_date) {
			frm._alt_category_before = frm.doc.alt_forecast_category;
			return;
		}
		verify_won(frm, frm._alt_category_before);
	},

	// Expected Turnover = Amount x Probability (setup/zoho_deal.py)
	opportunity_amount: (frm) => show_expected(frm),
	probability: (frm) => show_expected(frm),
	alt_expected_revenue: (frm) => note_expected(frm),

	refresh(frm) {
		frm._alt_category_before = frm.doc.alt_forecast_category;
		note_expected(frm);
		if (!frm.is_dirty()) {
			frm._alt_saved_stage = frm.doc.sales_stage;
			frm._alt_stage_asked = null;
		}
		if (frm.is_new()) {
			frm.$wrapper.find(".alt-stage-bar").remove(); // of the Deal opened before
			return;
		}

		// ERPNext adds its buttons after this handler runs
		setTimeout(() => {
			frm.remove_custom_button(__("Quotation"), __("Create"));
			// asked from suppliers: for the purchase roles; without any item left the Create button goes too
			const purchase = frappe.user.has_role(["Purchase User", "Purchase Executive", "Purchase Manager", "Purchase Master Manager"]);
			for (const [doctype, label] of [
				["Supplier Quotation", __("Supplier Quotation")],
				["Request for Quotation", __("Request For Quotation")],
			]) {
				if (!purchase || !frappe.model.can_create(doctype)) frm.remove_custom_button(label, __("Create"));
			}
		}, 0);

		show_create_buttons(frm);
		show_stage_links(frm);
		show_stage_bar(frm);

		if (frm.doc.alt_quotation) {
			frm.add_custom_button(__("Quotation"), () => frappe.set_route("Form", "Quotation", frm.doc.alt_quotation), __("View"));
			frm.set_intro(
				__("The amount and the Sales Stage follow Quotation {0} and its revisions.", [
					`<b>${frappe.utils.escape_html(frm.doc.alt_quotation)}</b>`,
				]),
				"blue"
			);
		}
	},
});
