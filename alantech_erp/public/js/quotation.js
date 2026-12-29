// Quotation: approval flow and Deal (alantech_erp/sales, ClickUp CRM-F05 / F06 / F07).
// Made from a submitted Estimation, a Technical Offer, or directly. Level 1 by the creator's
// Sales Manager (a Sales Manager's own quotation: another Sales Manager), Level 2 (above the Selling Settings limit) by the Sales Director, both from the
// Sales Person tree; then the client decision, all through the "ALT Quotation Approval" workflow.
// Create Deal makes the (optional) Deal from the quotation.

const ALT_CLIENT_APPROVED = "Client Approved";
const ALT_REJECTED = "Rejected";
const ALT_PENDING_MANAGER = "Pending Manager Approval";
const ALT_PENDING_LEVEL_2 = "Pending Level 2 Approval";
const ALT_PENDING_MD = "Pending Managing Director Approval";
// waiting states and the user field of the approver who acts in each (the workflow's Approval Steps)
const ALT_ACTING_FIELD = {
	"Pending Manager Approval": "alt_level_1_user",
	[ALT_PENDING_LEVEL_2]: "alt_level_2_user",
	"Pending Finance Approval": "alt_level_2_user",
	[ALT_PENDING_MD]: "alt_level_3_user",
};
const ALT_REJECT_ACTION = "Reject";
const ALT_APPROVE_ACTION = "Approve";
const ALT_APPROVE_ALL_ACTION = "Approve All Levels"; // the workflow's All Levels Approved By (Role)
const ALT_CLIENT_REJECTED_ACTION = "Client Rejected";
// how a quotation is lost = the Sales Stage its Deal gets (alantech_erp/sales/__init__.py LOST_STAGES)
const ALT_LOST_STAGES = ["Closed Lost", "Closed-Lost to Competition", "Cancelled"];
const ALT_APPROVED = "Approved";
const ALT_SENT_TO_CLIENT = "Sent to Client";
const ALT_SEND_ACTION = "Send to Client";
// fixed once approved (alantech_erp/sales/quotation.py check_approved_changes)
const ALT_APPROVED_FIXED_FIELDS = [
	"quotation_to",
	"party_name",
	"currency",
	"conversion_rate",
	"selling_price_list",
	"items",
	"taxes_and_charges",
	"taxes",
	"apply_discount_on",
	"additional_discount_percentage",
	"discount_amount",
	"coupon_code",
];

frappe.ui.form.on("Quotation", {
	setup(frm) {
		// no Prospect flow (alantech_erp/sales/prospect.py)
		frm.set_query("quotation_to", () => ({
			filters: { name: ["in", ["Customer", "Lead", "CRM Deal"]] },
		}));
		frm.set_query("alt_estimation", () => ({
			filters: {
				docstatus: 1,
				customer: frm.doc.quotation_to === "Customer" ? frm.doc.party_name || "" : "__none__",
			},
		}));
		// Items: only stock items that are allowed for sales (Maintain Stock and Allow Sales on the Item)
		frm.set_query("item_code", "items", () => ({
			filters: { is_stock_item: 1, is_sales_item: 1 },
		}));

		// Approver picker: any Sales Manager of the company (alantech_erp/sales/approval_routing.py)
		frm.set_query("alt_sales_manager", () => ({
			query: "alantech_erp.sales.approval_routing.approver_query",
			filters: { role: "Sales Manager", exclude: frm.doc.owner || frappe.session.user },
		}));
		frm.set_df_property("alt_sales_manager", "filter_description", __("Users with the {0} role", [__("Sales Manager")]));
		// Deal Name: the open Deals of this customer
		frm.set_query("opportunity", () => ({
			filters: {
				opportunity_from: frm.doc.quotation_to || "Customer",
				party_name: frm.doc.party_name || "__none__",
				status: ["not in", ["Lost", "Closed", "Converted"]],
			},
		}));
		frm.set_query("alt_technical_offer", () => ({
			filters: {
				docstatus: ["<", 2],
				...(frm.doc.alt_estimation
					? { estimation: frm.doc.alt_estimation }
					: { customer: frm.doc.quotation_to === "Customer" ? frm.doc.party_name || "" : "__none__" }),
			},
		}));
	},

	onload(frm) {
		// Zoho's defaults, for a new quotation only (setup/zoho_quotation.py NEW_VALUES)
		if (!frm.is_new() || frm.doc.amended_from) return;
		for (const [field, value] of Object.entries({ alt_team: "Alantech India", alt_carrier: "Sea Freight" })) {
			if (!frm.doc[field]) frm.doc[field] = value;
		}
	},

	refresh(frm) {
		alt_quote_stage(frm);
		alt_address_label(frm);
		alt_show_estimations(frm);
		alt_add_deal_button(frm);
		alt_add_email_button(frm);
		if (!frm.doc.workflow_state) return; // workflow not active on this site

		// ERPNext adds its buttons after this handler runs; tidy up once they are on the page.
		setTimeout(() => {
			if (frm.doc.docstatus === 1) {
				// Approved prices are fixed; changes go through "Client Requested Revision"
				frm.remove_custom_button(__("Update Items"));
				if (frm.doc.workflow_state !== ALT_CLIENT_APPROVED) {
					frm.remove_custom_button(__("Sales Order"), __("Create"));
				}
			}
		}, 0);

		alt_show_approval_intro(frm);
		alt_lock_approved(frm);
		alt_add_change_approver_button(frm);
	},

	party_name(frm) {
		if (frm.doc.alt_estimation) frm.set_value("alt_estimation", null);
		if (frm.doc.alt_technical_offer) frm.set_value("alt_technical_offer", null);
		alt_show_estimations(frm);
	},

	quotation_to(frm) {
		alt_address_label(frm);
		alt_show_estimations(frm);
	},
	alt_estimation: (frm) => alt_show_estimations(frm),

	// Reject needs remarks; Approve asks for optional remarks (changes to make before sending).
	// Ask for them, store them, then let the workflow action run.
	before_workflow_action(frm) {
		// the status changes when the email is sent, not now
		if (frm.selected_workflow_action === ALT_SEND_ACTION) {
			alt_email_client(frm, true);
			return Promise.reject();
		}
		// Approve: the next approver (if the band has one), then the remarks (approval_picker.js)
		if (frm.selected_workflow_action === ALT_APPROVE_ACTION) {
			return alantech.approval.pick_next(frm, ALT_APPROVE_ACTION).then(() => alt_ask_approval_remarks(frm));
		}
		if (frm.selected_workflow_action === ALT_APPROVE_ALL_ACTION) {
			return alt_ask_approval_remarks(frm, true);
		}
		if (frm.selected_workflow_action === ALT_CLIENT_REJECTED_ACTION) return alt_ask_lost_as(frm);
		// Submit / Resubmit: popup to pick the Sales Manager
		if (frm.selected_workflow_action !== ALT_REJECT_ACTION) {
			return alantech.approval.pick_next(frm, frm.selected_workflow_action);
		}

		frappe.dom.unfreeze(); // the workflow froze the page; the dialog has to be usable
		return new Promise((resolve, reject) => {
			let done = false;
			// a Dialog, not frappe.prompt: prompt hides the dialog before its callback runs, so onhide would
			// reject first and the workflow action would never start
			const dialog = new frappe.ui.Dialog({
				title: __("Reject Quotation {0}", [frm.doc.name]),
				fields: [
					{
						fieldname: "remarks",
						fieldtype: "Small Text",
						label: __("Reason for Rejection"),
						description: __("The salesperson sees this and resubmits after the changes."),
						reqd: 1,
					},
				],
				primary_action_label: __("Reject"),
				primary_action({ remarks }) {
					done = true;
					dialog.hide();
					frappe
						.call({
							method: "alantech_erp.sales.quotation.set_rejection_remarks",
							args: { name: frm.doc.name, remarks },
							freeze: true,
						})
						.then(() => {
							frappe.dom.freeze(); // balanced by the workflow's own unfreeze
							resolve();
						}, reject);
				},
			});
			dialog.onhide = () => {
				if (!done) reject(); // cancelled: no workflow action
			};
			dialog.show();
		});
	},
});

// Quote Stage follows the approval flow; while the client has the quotation the salesperson picks one of
// these (alantech_erp/sales/quote_stage.py)
const ALT_WITH_CLIENT = ["Open", "Negotiation", "Final offer submission", "On Hold"];

function alt_quote_stage(frm) {
	if (!frm.fields_dict.alt_quote_stage) return;
	if (frm.is_new() && !frm.doc.alt_quote_stage) frm.doc.alt_quote_stage = "Draft";
	const pick = frm.doc.docstatus === 1 && ALT_WITH_CLIENT.includes(frm.doc.alt_quote_stage) &&
		(!frm.doc.workflow_state || frm.doc.workflow_state === ALT_SENT_TO_CLIENT);
	if (pick) frm.set_df_property("alt_quote_stage", "options", ALT_WITH_CLIENT);
	else frm.set_df_property("alt_quote_stage", "options", ["", ...new Set([...ALT_WITH_CLIENT, frm.doc.alt_quote_stage || ""])]);
	frm.set_df_property("alt_quote_stage", "read_only", pick ? 0 : 1);
	frm.refresh_field("alt_quote_stage");
}

// ERPNext sets it on every refresh, after this script
function alt_address_label(frm) {
	setTimeout(() => {
		frm.set_df_property("customer_address", "label", __("Billing Address"));
	}, 0);
}

// The Estimation this quotation was made from, or without one the customer's Estimations, also those made
// after the quotation (submitted ones too): amount, and the number that opens its print in a new tab
// (sales/quotation.py get_estimations)
function alt_show_estimations(frm) {
	const clear = () => {
		frm.__alt_est_msg?.remove();
		frm.__alt_est_msg = null;
	};
	const estimation = frm.doc.alt_estimation;
	const party = frm.doc.docstatus < 2 ? frm.doc.party_name : null;
	const customer = frm.doc.quotation_to === "Customer" ? party : null;
	const lead = frm.doc.quotation_to === "Lead" ? party : null;
	const seq = (frm.__alt_est_seq = (frm.__alt_est_seq || 0) + 1);
	if (!estimation && !customer && !lead) return clear();
	const docname = frm.docname;
	frappe
		.xcall("alantech_erp.sales.quotation.get_estimations", { estimation, customer, lead })
		.then(({ rows, more, can_print }) => {
			if (seq !== frm.__alt_est_seq || docname !== frm.docname) return; // another customer or document by now
			clear();
			if (!rows.length) return;
			const esc = frappe.utils.escape_html;
			const status = [__("Draft"), __("Submitted"), __("Cancelled")];
			const link = (href, text) => `<a href="${href}" target="_blank" rel="noopener">${text}</a>`;
			const form = (r) => frappe.utils.get_form_link("Estimation", r.name);
			const print = (r) => `/desk/print/Estimation/${encodeURIComponent(r.name)}`;
			const line = (r) =>
				link(can_print ? print(r) : form(r), `<b>${esc(r.name)}</b>`) +
				` &nbsp;·&nbsp; ${__("Amount")}: <b>${esc(format_currency(r.grand_selling_price, r.currency))}</b>` +
				` &nbsp;·&nbsp; ${status[r.docstatus]}, ${frappe.datetime.str_to_user(r.estimation_date) || ""}` +
				(can_print ? ` &nbsp;·&nbsp; ${link(form(r), __("Open"))}` : "");
			const est = rows[0];
			const gap = estimation && est.currency === frm.doc.currency ? flt(est.grand_selling_price) - flt(frm.doc.net_total) : 0;
			const below = gap > 1
				? `<div style="margin-top:4px;color:var(--red-600,#c2410c)">${__("This quotation is {0} below the estimation price (before tax).", [
						`<b>${esc(format_currency(gap, frm.doc.currency))}</b>`,
				  ])}</div>`
				: "";
			const html = estimation
				? `${__("Estimation")} ${line(est)}${below}`
				: `<b>${__("Estimations of this customer")}</b><ul style="margin:4px 0 0;padding-inline-start:18px">${rows
						.map((r) => `<li>${line(r)}</li>`)
						.join("")}${more ? `<li>${__("and {0} more", [more])}</li>` : ""}</ul>`;
			frm.__alt_est_msg = frm.layout.show_message(`<div class="alt-estimations">${html}</div>`, "blue");
		})
		.catch(() => {});
}

// an Estimation made in another tab shows when the user comes back to the quotation
document.addEventListener("visibilitychange", () => {
	const frm = window.cur_frm;
	if (!document.hidden && frm?.doctype === "Quotation" && frm.doc && frm.layout) alt_show_estimations(frm);
});

// Email form for the client: To, subject, message (Email Template "Quotation to Client") and the PDF are
// filled in. It opens only when the site has an outgoing Email Account (alantech_erp/sales/quotation_email.py).
//   Send to Client   change_status: Send submits the quotation and sends the email together; closing the
//                    form or an error leaves the quotation Approved
//   Email to Client  a quotation sent before, emailed again
function alt_email_client(frm, change_status) {
	return frappe
		.xcall("alantech_erp.sales.quotation_email.get_client_email", {
			name: frm.doc.name,
			send_to_client: change_status ? 1 : 0,
		})
		.then((mail) => {
			const Composer = change_status ? alt_status_composer() : frappe.views.CommunicationComposer;
			const composer = new Composer({
				frm,
				doc: frm.doc,
				title: __("Email Quotation to Client"),
				recipients: mail.recipients,
				subject: mail.subject,
				message: mail.message,
				attach_document_print: true,
			});
			// scheduled for later, the status would change before the email goes out
			if (change_status) composer.dialog.$wrapper.find(".email-composer-send-toggle").hide();
			if (!mail.recipients) {
				frappe.show_alert({ message: __("The client has no email address. Enter it in To."), indicator: "orange" });
			} else {
				// To is filled in: close its suggestions, they cover the message
				composer.dialog.$wrapper.one("shown.bs.modal", () =>
					setTimeout(() => composer.dialog.fields_dict.recipients.$input?.trigger("blur"), 300)
				);
			}
		})
		.catch(() => {}); // the server's message is shown
}

// Frappe's email form, sending through send_to_client, which also changes the status.
function alt_status_composer() {
	return class extends frappe.views.CommunicationComposer {
		send_email(btn, form_values, ...rest) {
			if (!form_values.recipients && !form_values.cc && !form_values.bcc) {
				frappe.msgprint(__("Enter the client's email address in To."));
				return;
			}
			// Frappe closes the form before it sends; here it stays open until the email has gone out
			const hide = this.dialog.hide;
			this.dialog.hide = () => {};
			// Frappe collects the arguments and calls the server at once; only that one call is changed
			const call = frappe.call;
			frappe.call = (opts) => {
				frappe.call = call;
				return call.call(frappe, {
					...opts,
					method: "alantech_erp.sales.quotation_email.send_to_client",
					freeze: true,
					freeze_message: __("Sending the email..."),
					// no Undo as in Frappe's own: the quotation is submitted
					callback: (r) => {
						if (r.exc) return;
						this.dialog.hide();
						this.clear_cache();
						if (r.message?.emails_not_sent_to) {
							frappe.msgprint(
								__("Email not sent to {0} (unsubscribed / disabled)", [
									frappe.utils.escape_html(r.message.emails_not_sent_to),
								])
							);
						}
						frappe.show_alert({ message: __("Email sent. The quotation is now Sent to Client."), indicator: "green" });
						this.frm.reload_doc();
					},
				});
			};
			try {
				return super.send_email(btn, form_values, ...rest);
			} finally {
				frappe.call = call;
				this.dialog.hide = hide;
			}
		}
	};
}

function alt_add_email_button(frm) {
	if (frm.doc.docstatus !== 1 || !frappe.model.can_email("Quotation", frm)) return;
	if (frm.doc.workflow_state && ![ALT_SENT_TO_CLIENT, ALT_CLIENT_APPROVED].includes(frm.doc.workflow_state)) return;
	frm.add_custom_button(__("Email to Client"), () => alt_email_client(frm));
}

function alt_emailed(frm) {
	// the form's list does not say sent or received; a client's reply also means one has gone out
	const mails = (frm.get_docinfo() || {}).communications || [];
	return mails.some((c) => c.communication_medium === "Email");
}

// Client Rejected popup: how it was lost, then the workflow action runs.
function alt_ask_lost_as(frm) {
	frappe.dom.unfreeze(); // the workflow froze the page; the dialog has to be usable
	return new Promise((resolve, reject) => {
		let done = false;
		const dialog = new frappe.ui.Dialog({
			title: __("Client Rejected Quotation {0}", [frm.doc.name]),
			fields: [
				{
					fieldname: "lost_as",
					fieldtype: "Select",
					label: __("Lost As"),
					options: ALT_LOST_STAGES,
					default: ALT_LOST_STAGES[0],
					description: frm.doc.opportunity ? __("The Deal moves to this Sales Stage.") : "",
					reqd: 1,
				},
				{
					fieldname: "competitor",
					fieldtype: "Link",
					options: "Competitor",
					label: __("Competitor"),
					depends_on: `eval:doc.lost_as=="${ALT_LOST_STAGES[1]}"`,
				},
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
			],
			primary_action_label: __("Client Rejected"),
			primary_action({ lost_as, competitor, reason }) {
				done = true;
				dialog.hide();
				frappe
					.call({
						method: "alantech_erp.sales.quotation.set_client_rejection",
						args: { name: frm.doc.name, lost_as, competitor: competitor || "", reason: reason || "" },
						freeze: true,
					})
					.then(() => {
						frappe.dom.freeze(); // balanced by the workflow's own unfreeze
						resolve();
					}, reject);
			},
		});
		dialog.onhide = () => {
			if (!done) reject(); // cancelled: no workflow action
		};
		dialog.show();
	});
}

// Approve popup: remarks for the salesperson (the next approver is picked before this popup).
function alt_ask_approval_remarks(frm, all_levels) {
	frappe.dom.unfreeze(); // the workflow froze the page; the dialog has to be usable
	return new Promise((resolve, reject) => {
		let done = false;
		const dialog = new frappe.ui.Dialog({
			title: all_levels
				? __("Approve All Levels of Quotation {0}", [frm.doc.name])
				: __("Approve Quotation {0}", [frm.doc.name]),
			fields: [
				{
					fieldname: "remarks",
					fieldtype: "Small Text",
					label: __("Approval Remarks / Changes Required"),
					description: __(
						"Optional. Changes the salesperson must make before sending it to the client (validity, payment terms, delivery, notes...). Items and prices stay as approved."
					),
				},
			],
			primary_action_label: all_levels ? __("Approve All Levels") : __("Approve"),
			primary_action({ remarks }) {
				done = true;
				dialog.hide();
				frappe
					.call({
						method: "alantech_erp.sales.quotation.set_approval_remarks",
						args: { name: frm.doc.name, remarks: remarks || "" },
						freeze: true,
					})
					.then(() => {
						frappe.dom.freeze(); // balanced by the workflow's own unfreeze
						resolve();
					}, reject);
			},
		});
		dialog.onhide = () => {
			if (!done) reject(); // cancelled: no workflow action
		};
		dialog.show();
	});
}

// Approved, not yet sent: the owner may change the other details, not the approved prices.
function alt_lock_approved(frm) {
	if (frm.doc.workflow_state !== ALT_APPROVED || frm.doc.docstatus !== 0) return;
	const owner = frm.doc.owner === frappe.session.user || frappe.user.has_role("System Manager");
	if (!owner) {
		frm.disable_form();
		return;
	}
	for (const field of ALT_APPROVED_FIXED_FIELDS) {
		if (frm.fields_dict[field]) frm.set_df_property(field, "read_only", 1);
	}
}

function alt_show_approval_intro(frm) {
	const esc = frappe.utils.escape_html;
	const state = frm.doc.workflow_state;

	if (state === ALT_APPROVED && frm.doc.docstatus === 0) {
		// the approvers and their remarks are in the comments (sales/quotation.py _remarks_comment)
		const message =
			frm.doc.owner === frappe.session.user
				? __("Approved. Make any changes asked for (see the comments; items and prices are fixed), save, then use <b>Send to Client</b>: the email form opens, and once the email is sent the status changes and it cannot be edited.")
				: __("Approved. Only {0} can change it before it is sent to the client.", [
						frappe.utils.escape_html(frappe.user.full_name(frm.doc.owner) || frm.doc.owner),
				  ]);
		frm.set_intro(message, "green");
		return;
	}

	if (state === ALT_SENT_TO_CLIENT && frm.doc.docstatus === 1 && !alt_emailed(frm)) {
		frm.set_intro(__("Marked as sent to the client, but not emailed from here. Use <b>Email to Client</b> to send it."), "blue");
		return;
	}

	if (state === ALT_REJECTED && frm.doc.alt_rejection_remarks) {
		frm.set_intro(
			__("Rejected by {0}: {1}<br>Make the changes and use <b>Resubmit</b>.", [
				esc(frappe.user.full_name(frm.doc.alt_rejected_by) || frm.doc.alt_rejected_by || ""),
				esc(frm.doc.alt_rejection_remarks),
			]),
			"red"
		);
		return;
	}
	const name_of = (user) => esc(frappe.user.full_name(user) || user || "");
	const acting = ALT_ACTING_FIELD[state];
	if (acting && frm.doc.docstatus === 0) {
		const who = frm.doc[acting] ? name_of(frm.doc[acting]) : __("the approver");
		frm.set_intro(__("Waiting for approval by {0}.", [who]), "orange");
		return;
	}
	if (frm.doc.docstatus === 0 && frm.doc.quotation_to === "Lead") {
		frm.set_intro(
			__("Convert the Lead to a Customer (Company or Individual) before this quotation goes for approval."),
			"orange"
		);
		return;
	}
	if (frm.doc.docstatus === 0 && !frm.is_new()) {
		const manager = frm.doc.alt_sales_manager ? name_of(frm.doc.alt_sales_manager) : __("the Sales Manager");
		frm.set_intro(
			frm.doc.alt_estimation
				? __("Priced from Estimation {0}. Submit for approval when ready; {1} approves before it goes to the client.", [
						`<b>${esc(frm.doc.alt_estimation)}</b>`,
						manager,
				  ])
				: __("Submit for approval when ready; {0} approves before it goes to the client.", [manager]),
			"blue"
		);
	}
}

// Change Approver: the approver acting now (or System Manager) hands a pending quotation to another
// approver of the same role, with a reason. Level 1 changes also update the picked Sales Manager.
// The role and acting user come from the server (the workflow's Approval Steps, sales/approval_routing.py).
function alt_add_change_approver_button(frm) {
	if (frm.is_new() || frm.doc.docstatus !== 0) return;
	if (!ALT_ACTING_FIELD[frm.doc.workflow_state]) return;
	frappe.call({
		method: "alantech_erp.sales.approval_routing.pending_approver",
		args: { doctype: frm.doc.doctype, name: frm.doc.name },
		callback(r) {
			const step = r.message;
			if (!step) return;
			if (frappe.session.user !== step.acting && !frappe.user_roles.includes("System Manager")) return;
			alt_show_change_approver(frm, step);
		},
	});
}

function alt_show_change_approver(frm, step) {
	// all approvals for a period, not only this quotation (Approval Delegation)
	frm.add_custom_button(__("Delegate Approvals"), () =>
		frappe.new_doc("Approval Delegation", { manager: step.acting })
	);
	frm.add_custom_button(__("Change Approver"), () => {
		const role = step.role;
		const dialog = new frappe.ui.Dialog({
			title: __("Change Approver"),
			fields: [
				{
					fieldname: "new_user",
					fieldtype: "Link",
					options: "User",
					label: __("New Approver"),
					filter_description: __("Users with the {0} role", [__(role)]),
					reqd: 1,
					get_query: () => ({
						query: "alantech_erp.sales.approval_routing.approver_query",
						filters: { role, exclude: step.exclude },
					}),
				},
				{
					fieldname: "reason",
					fieldtype: "Small Text",
					label: __("Reason"),
					reqd: 1,
					description: __("For example: on leave, travelling, conflict of interest"),
				},
			],
			primary_action_label: __("Change"),
			primary_action(values) {
				frappe.call({
					method: "alantech_erp.sales.approval_routing.change_approver",
					args: {
						doctype: frm.doc.doctype,
						name: frm.doc.name,
						new_user: values.new_user,
						reason: values.reason,
					},
					freeze: true,
					callback() {
						dialog.hide();
						frm.reload_doc();
					},
				});
			},
		});
		dialog.show();
	});
}

// Create Deal: the optional Deal, filled from the quotation (amount = quote value).
function alt_add_deal_button(frm) {
	if (frm.is_new() || frm.doc.docstatus === 2 || frm.doc.quotation_to !== "Customer") return;
	if (frm.doc.opportunity) {
		frm.add_custom_button(__("Deal"), () => frappe.set_route("Form", "Opportunity", frm.doc.opportunity), __("View"));
		return;
	}
	if (!frappe.model.can_create("Opportunity")) return;
	frm.add_custom_button(__("Create Deal"), () => {
		// the Pipeline options are the Opportunity's own field (custom field alt_pipeline), read when the dialog opens
		frappe.model.with_doctype("Opportunity", () => {
			const pipelines = (frappe.meta.get_docfield("Opportunity", "alt_pipeline")?.options || "")
				.split("\n")
				.filter(Boolean);
			const dialog = new frappe.ui.Dialog({
				title: __("Create Deal"),
				fields: [
					{
						fieldtype: "HTML",
						options: `<p class="text-muted">${__(
							"Deal amount: {0}. The amount and the Sales Stage follow this quotation (approval, client, revisions).",
							[format_currency(frm.doc.grand_total, frm.doc.currency)]
						)}</p>`,
					},
					{
						fieldname: "pipeline",
						fieldtype: "Select",
						label: __("Pipeline"),
						options: [""].concat(pipelines).join("\n"),
						reqd: 1,
					},
					{ fieldname: "probability", fieldtype: "Percent", label: __("Probability"), default: 50, reqd: 1 },
					{
						fieldname: "expected_closing",
						fieldtype: "Date",
						label: __("Expected Closing Date"),
						default: frm.doc.valid_till,
					},
					{
						fieldname: "opportunity_owner",
						fieldtype: "Link",
						options: "User",
						label: __("Deal Owner"),
						default: frm.doc.owner,
					},
				],
				primary_action_label: __("Create"),
				primary_action(values) {
					frappe
						.call({
							method: "alantech_erp.sales.deal.make_deal",
							args: { quotation: frm.doc.name, ...values },
							freeze: true,
						})
						.then(({ message }) => {
							dialog.hide();
							frappe.show_alert({ message: __("Deal {0} created", [message]), indicator: "green" });
							frm.reload_doc();
						});
				},
			});
			dialog.show();
		});
	});
}
