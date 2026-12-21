// Deal (Opportunity): created from the Quotation (Create Deal), not the other way round.
// Its amount and Sales Stage follow the quotation; the Estimation belongs to the Customer.
// No Prospect flow (alantech_erp/sales/prospect.py).

// Alantech sales stages, in pipeline order (alantech_erp/sales/__init__.py SALES_STAGES)
const ALT_SALES_STAGES = [
	"Quotation Draft",
	"Quotation Revision",
	"Quotation Approval",
	"Quotation Approved",
	"Quotation Sent",
	"Client Accepted",
	"Lost",
];

// Stage probability / category as set in CRM Settings > Deal Stages (falls back to the Sales Stage)
function stage_defaults(stage) {
	return frappe.xcall("alantech_erp.sales.forecast.stage_defaults_for_form", { stage });
}

// Sales Stage and Probability on the Deal form: each gets a link to the Sales Stage record. The probability
// also shows the stage's default, which it is set from when the stage changes.
function show_stage_links(frm) {
	const stage = frm.doc.sales_stage;
	const slug = frappe.router.slug("Sales Stage");
	const url = `/app/${slug}/${encodeURIComponent(stage || "")}`;

	if (frm.page && stage) {
		frm.add_custom_button(__("Sales Stage"), () => frappe.set_route("Form", "Sales Stage", stage), __("View"));
	}

	if (!stage) {
		frm.set_df_property("sales_stage", "description", "");
		frm.set_df_property("probability", "description", "");
		return;
	}

	const link = `<a href="${url}" class="alt-stage-link" data-stage="${frappe.utils.escape_html(stage)}">${frappe.utils.escape_html(stage)}</a>`;
	frm.set_df_property("sales_stage", "description", __("Open {0}", [link]));

	show_probability_hint(frm);
}

function show_probability_hint(frm) {
	const stage = frm.doc.sales_stage;
	if (!stage) return;
	const link = `<a href="/app/${frappe.router.slug("Sales Stage")}/${encodeURIComponent(stage)}" class="alt-stage-link" data-stage="${frappe.utils.escape_html(stage)}">${frappe.utils.escape_html(stage)}</a>`;
	stage_defaults(stage).then((d) => {
		if (frm.doc.sales_stage !== stage) return;
		frm.set_df_property("probability", "description", __("Default for {0}: {1}%", [link, flt(d.probability)]));
	});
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
		stage_defaults(stage).then((d) => {
			if (frm.doc.sales_stage !== stage) return; // changed again while loading
			if (d.probability === null || d.probability === undefined) return;
			frm.set_value("probability", flt(d.probability));
			show_probability_hint(frm);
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

	refresh(frm) {
		frm._alt_category_before = frm.doc.alt_forecast_category;
		if (frm.is_new()) return;

		// ERPNext adds its buttons after this handler runs
		setTimeout(() => frm.remove_custom_button(__("Quotation"), __("Create")), 0);

		show_stage_links(frm);

		if (frm.doc.alt_quotation) {
			frm.add_custom_button(__("Quotation"), () => frappe.set_route("Form", "Quotation", frm.doc.alt_quotation), __("View"));
			frm.set_intro(
				__("Created from Quotation {0}; the amount and the Sales Stage follow the quotation and its revisions.", [
					`<b>${frappe.utils.escape_html(frm.doc.alt_quotation)}</b>`,
				]),
				"blue"
			);
		}
	},
});
