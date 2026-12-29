// Documents tab on Employee: lists this employee's Document records and opens a new one for upload.
// Loaded through doctype_js in hooks.py. ERPNext's own Employee script keeps working alongside it.

frappe.ui.form.on("Employee", {
	setup(frm) {
		alantech.mark_salutation_form(frm); // Salutation sits in the First Name box, from the first draw
	},
	refresh(frm) {
		window.alt_release_employee_open_loader?.(); // the form has drawn: end the Add Employee loader
		alt_employee_docs.render(frm);
		alt_notice_period.render(frm);
		alt_hr_only_sections(frm);
		alt_salutation_in_first_name(frm);
		alt_auto_grow.setup(frm);
		alt_help_tooltips.apply(frm);
		alt_uniform_deduction(frm);
		if (frm.is_new()) {
			frm.meta.fields.forEach(df => {
				if (df.reqd) {
					frm.set_df_property(df.fieldname, 'reqd', 0);
				}
			});
		}
		// Company Policy card on Connections: open the policy list
		if (!frm.is_new()) {
			setTimeout(() => {
				// the form may be gone by now (e.g. the Assets not returned alert opened a handover)
				if (!frm.dashboard || !frm.dashboard.wrapper) return;
				frm.dashboard.wrapper
					.find('.document-link[data-doctype="Company Policy"]')
					.off("click")
					.on("click", (e) => {
						e.preventDefault();
						e.stopPropagation();
						frappe.set_route("List", "Company Policy");
					});
			}, 500);
		}
		if (frm.is_new() || !frappe.model.can_read("Employee Asset Handover")) return;
			const handover = "Employee Asset Handover";

			if (frappe.model.can_create(handover)) {
				// only HR issues assets; an employee's own handover is a Receipt
				if (frm.doc.status === "Active" && frappe.model.can_submit(handover)) {
					frm.add_custom_button(__("Issue Asset"), () =>
						frappe.new_doc(handover, { transaction_type: "Issue", employee: frm.doc.name }), __("Assets"));
				}
				frm.add_custom_button(__("Return Assets"), () =>
					frappe.new_doc(handover, { transaction_type: "Receipt", employee: frm.doc.name }), __("Assets"));
			}
			frm.add_custom_button(__("Handover History"), () =>
				frappe.set_route("List", handover, { employee: frm.doc.name }), __("Assets"));
			// an asset the employee lost: recover its value from salary (ClickUp 14yr2e58x82)
			if (frappe.model.can_create("Asset Salary Deduction")) {
				frm.add_custom_button(__("Deduct Missing Asset"), () =>
					frappe.new_doc("Asset Salary Deduction", { reason: "Missing", employee: frm.doc.name }), __("Assets"));
			}

			const leaving = frm.doc.status === "Left" || frm.doc.relieving_date || frm.doc.resignation_letter_date;
			if (!leaving) return;
			frappe
				.call({
					method: "alantech_erp.alantech.doctype.employee_asset_handover.employee_asset_handover.get_employee_assets",
					args: { employee: frm.doc.name },
				})
				.then(({ message: assets = [] }) => {
					if (!assets.length) return;
					// grouped assets with their quantity (ClickUp 14yr2e58hbm)
					const names = assets
						.map((a) => frappe.utils.escape_html(a.asset_name || a.asset) + ((a.qty || 1) > 1 ? ` × ${a.qty}` : ""))
						.join(", ");
					// the alert opens a new Asset Handover (Return) for this employee, their assets
					// filled in (Get Assets Held runs on load)
					const can_return = frappe.model.can_create(handover);
					const $alert = frm.dashboard.set_headline_alert(
						__("Assets not returned ({0}): {1}", [assets.length, names]) +
						(can_return ? ` <a class="alt-return-assets" href="#">${__("Return Assets")} &rarr;</a>` : ""),
						"orange"
					);
					if (can_return && $alert) {
						$alert.addClass("alt-return-alert").css("cursor", "pointer").on("click", (e) => {
							if ($(e.target).closest(".close-message").length) return; // × only closes it
							e.preventDefault();
							frappe.new_doc(handover, { transaction_type: "Receipt", employee: frm.doc.name });
						});
					}
			});
	},
	onload(frm) {
		frm.set_df_property("cell_number", "description", __("Select the country code, then enter the number"));
	},
	first_name: (frm) => alt_check_name(frm, "first_name"),
	last_name: (frm) => alt_check_name(frm, "last_name"),
	cell_number(frm) {
		// The Phone field sets the typed digits first and adds the country code ("+91-...") right
		// after: only the value with the code is checked (a number left without one fails on save)
		const mobile = frm.doc.cell_number || "";
		const field = frm.fields_dict.cell_number;
		const show = (error) => {
			field.df.invalid = !!error;
			field.set_invalid();
			field.set_description(
				error
					? `<span class="text-danger">${error}</span>`
					: __("Select the country code, then enter the number")
			);
		};
		if (!mobile.startsWith("+")) {
			if (!mobile) show(null);
			return;
		}
		frappe
			.xcall("alantech_erp.setup.employee_validation.check_mobile_number", { mobile })
			.then((error) => frm.doc.cell_number === mobile && show(error));
	},
	alt_nationality(frm) {
		// the phone control is the field itself (fields_dict); its picker changes the shown code
		// and, when a number is typed, the stored value too. Not rendered yet: set the value.
		const phone = frm.fields_dict.cell_number;
		const country = frm.doc.alt_nationality;
		if (country && phone?.country_codes?.[country] && phone.country_code_picker) {
			phone.country_code_picker.on_change(country, false);
			return;
		}
		alt_mobile_code_for_nationality(frm);
	},
});

// First Name / Last Name: letters and spaces only, said under the field as soon as it is typed. The save
// checks it too (setup/employee_validation.py validate_employee_name).
function alt_check_name(frm, fieldname) {
	const field = frm.fields_dict[fieldname];
	if (!field) return;
	const invalid = !/^[\p{L}\p{M}\u200c\u200d ]*$/u.test((frm.doc[fieldname] || "").trim());
	field.df.invalid = invalid;
	field.set_invalid();
	field.set_description(
		invalid ? `<span class="text-danger">${__("Letters only, no numbers or symbols.")}</span>` : ""
	);
}

// Mobile dial code follows the Nationality (Frappe country data: "+971"). The typed digits are kept
// ("+91-9876543210" -> "+971-9876543210"). With no mobile number yet, nothing is stored.
async function alt_mobile_code_for_nationality(frm) {
	const country = frm.doc.alt_nationality;
	const mobile = frm.doc.cell_number || "";
	if (!country || !mobile.startsWith("+")) return;
	const info = (await frappe.xcall("frappe.geo.country_info.get_country_timezone_info"))?.country_info;
	const isd = info?.[country]?.isd;
	const digits = mobile.replace(/^\+\d+-?/, "");
	if (!isd || !digits || frm.doc.alt_nationality !== country) return;
	frm.set_value("cell_number", `${isd}-${digits}`);
}

// For the HR department only. Others who can open an Employee (an employee viewing their own
// record) do not see these sections and fields of the Personal tab, nor these tabs.
const ALT_HR_ONLY_SECTIONS = [
	"erpnext_user", // User Details
	"company_details_section",
	"health_insurance_section",
	"passport_details_section",
	// fields in Contact Details
	"company_email",
	"prefered_contact_email",
	// tabs
	"attendance_and_leave_details", // Employment
	"salary_information", // Payroll
	"exit",
	"alt_notice_period_tab",
];

// Salutation picked inside the First Name box: shared with the Lead form (salutation_first_name.js)
function alt_salutation_in_first_name(frm) {
	alantech.salutation_in_first_name(frm);
}

// Job Description (Text Editor), Family Background and Health Details (Small Text) grow with
// their text. Job Description: taller and wider, up to the column width. Family Background and
// Health Details: full column width, taller as lines are added.
// The CSS is added here, not in alantech_desk.css: that file is loaded without a version tag,
// so browsers keep an old copy after a rebuild.
// Field help texts (descriptions) shown as a tooltip on hover over the field, not under it.
// The red "... is required." lines (alt_inline_mandatory) and red errors (Passport Number) still
// show under the field.
const alt_help_tooltips = {
	apply(frm) {
		this.add_style();
		const $form = $(frm.wrapper);
		if ($form.hasClass("alt-help-as-tooltip")) return;
		// read at hover time: some help texts change while the form is open (Date of Birth, Mobile)
		$form.addClass("alt-help-as-tooltip").on("mouseenter", ".frappe-control", function () {
			const $group = $(this).children(".form-group").first();
			const $el = $group.length ? $group : $(this);
			const text = ($(this).find(".help-box").first().text() || "").replace(/\s+/g, " ").trim();
			if (text) $el.attr("title", text);
			else $el.removeAttr("title");
		});
	},

	add_style() {
		if (document.getElementById("alt-help-tooltip-style")) return;
		$("<style id='alt-help-tooltip-style'>")
			// an error written under a field (red text, e.g. a wrong Passport Number) stays visible
			.text(
				".alt-help-as-tooltip .form-layout .frappe-control .help-box:not(:has(.text-danger)) { display: none !important; }"
			)
			.appendTo(document.head);
	},
};

const alt_auto_grow = {
	EDITORS: ["custom_job_description"],
	TEXTAREAS: ["family_background", "health_details"],

	setup(frm) {
		this.add_style();
		// browsers without field-sizing (Firefox): grow the height from the script
		if (CSS.supports("field-sizing", "content")) return;
		this.TEXTAREAS.forEach((fieldname) => {
			const $input = frm.fields_dict[fieldname]?.$input;
			if (!$input || $input.data("alt-auto-grow")) return;
			const fit = () => {
				const el = $input.get(0);
				el.style.height = "auto";
				el.style.height = `${el.scrollHeight + 2}px`;
			};
			$input.data("alt-auto-grow", true).on("input", fit);
			setTimeout(fit, 0);
		});
	},

	add_style() {
		if (document.getElementById("alt-auto-grow-style")) return;
		const scoped = (names, inner) =>
			names.map((n) => `.frappe-control[data-fieldname="${n}"] ${inner}`).join(", ");
		const editors = this.EDITORS;
		const textareas = this.TEXTAREAS;
		$("<style id='alt-auto-grow-style'>")
			.text(
				`
${scoped(editors, ".control-input-wrapper")} {
	width: fit-content; min-width: min(100%, 480px); max-width: 100%;
}
${scoped(editors, ".ql-toolbar.ql-snow")} { width: 0; min-width: 100%; }
${scoped(editors, ".ql-editor")} {
	height: auto !important; min-height: 4.5em; resize: none; overflow-wrap: anywhere;
}
${scoped(textareas, "textarea")} {
	field-sizing: content;
	height: auto !important; min-height: 4.5em; max-height: none;
	width: 100%;
	resize: none; overflow: hidden; overflow-wrap: anywhere;
}
`
			)
			.appendTo(document.head);
	},
};

// Employee Self Service > My Profile (URL /desk/employee-self-service/...): only these tabs, for
// every role, HR included. The same form opened from HR & Payroll shows its usual tabs again.
const ALT_ESS_TABS = ["profile", "overview_tab", "basic_details_tab", "alt_documents_tab"]; // Profile, Overview, Personal, Documents

function alt_in_self_service() {
	return window.location.pathname.startsWith("/desk/employee-self-service/");
}

function alt_hr_only_sections(frm) {
	const is_hr = ["HR User", "HR Manager", "System Manager"].some((role) =>
		frappe.user.has_role(role)
	);
	const portal = alt_in_self_service();
	ALT_HR_ONLY_SECTIONS.forEach((fieldname) => alt_set_hidden(frm, fieldname, !is_hr));
	// the portal shows its tabs only, HR included; elsewhere every tab is back (the HR-only ones
	// were decided just above)
	frm.meta.fields
		.filter((df) => df.fieldtype === "Tab Break" && !ALT_ESS_TABS.includes(df.fieldname))
		.filter((df) => !ALT_HR_ONLY_SECTIONS.includes(df.fieldname) || is_hr)
		.forEach((df) => alt_set_hidden(frm, df.fieldname, portal || !!df.hidden));
	// tabs are re-checked with the sections
	frm.layout.refresh_sections();
}

// Hide / show a field, section or tab. frm.toggle_display alone is not enough for tabs and
// sections: Frappe reuses the layout for every employee opened and re-points only the fields to
// the open record's docfields, so a tab or section keeps the docfield of the first employee
// opened (an HR user opening their own record after another one saw every tab).
function alt_set_hidden(frm, fieldname, hidden) {
	frm.toggle_display(fieldname, !hidden);
	const layout = frm.layout || {};
	[...(layout.tabs || []), ...(layout.sections || [])]
		.filter((part) => part.df && part.df.fieldname === fieldname)
		.forEach((part) => (part.df.hidden = hidden ? 1 : 0));
}

const alt_employee_docs = {
	STATUS_COLOURS: { "Pending Approval": "orange", Approved: "green", Rejected: "red" },

	render(frm) {
		const field = frm.fields_dict.alt_documents_html;
		if (!field) return;
		const $wrapper = $(field.wrapper).empty();

		if (frm.is_new()) {
			$wrapper.html(`<p class="text-muted">${__("Save the employee before uploading documents.")}</p>`);
			return;
		}

		const $toolbar = $(`
			<div class="flex justify-between align-center" style="margin-bottom: var(--margin-md);">
				<div class="text-muted small alt-doc-count"></div>
				<div>
					<button class="btn btn-default btn-xs alt-doc-refresh">${__("Refresh")}</button>
					<button class="btn btn-primary btn-xs alt-doc-upload" style="margin-left: 6px;">
						${__("Upload Document")}
					</button>
				</div>
			</div>`).appendTo($wrapper);
		const $list = $(`<div class="alt-doc-list"></div>`).appendTo($wrapper);

		if (!frappe.model.can_create("Document")) $toolbar.find(".alt-doc-upload").remove();
		$toolbar.find(".alt-doc-upload").on("click", () => alt_employee_docs.upload(frm));
		$toolbar.find(".alt-doc-refresh").on("click", () => alt_employee_docs.load(frm, $list, $toolbar));

		// Load the documents only when this panel is actually shown (its accordion/tab is open and
		// scrolled into view). Opening an employee no longer makes the 4 document calls up front.
		let loaded = false;
		const start = () => {
			if (loaded) return;
			loaded = true;
			alt_employee_docs.load(frm, $list, $toolbar);
		};
		if ("IntersectionObserver" in window) {
			$list.html(`<p class="text-muted">${__("Documents load when this section is opened.")}</p>`);
			// a form refresh re-renders this panel: drop the observer of the previous render
			if (frm._alt_docs_observer) frm._alt_docs_observer.disconnect();
			const io = new IntersectionObserver((entries) => {
				if (entries.some((e) => e.isIntersecting)) {
					io.disconnect();
					start();
				}
			});
			frm._alt_docs_observer = io;
			io.observe($wrapper[0]);
		} else {
			start();
		}
	},

	upload(frm, document_type) {
		frappe.new_doc("Document", {
			reference_doctype: "Employee",
			reference_name: frm.doc.name,
			...(document_type ? { document_type } : {}),
		});
	},

	// One table: the mandatory document types first (Document Type Master > Mandatory at Joining,
	// ClickUp 14yr2e57mhp) with their documents, or a "Missing" row with Upload; then the optional
	// listed types (List on Employee Documents, e.g. Passport: "Not Uploaded" row); then the other
	// uploaded documents.
	load(frm, $list, $toolbar) {
		$list.html(`<p class="text-muted">${__("Loading...")}</p>`);
		const documents = frappe.db
			.get_list("Document", {
				filters: { reference_doctype: "Employee", reference_name: frm.doc.name },
				fields: ["name", "document_type", "card_number", "issue_date", "expiry_date", "approval_status", "submitted_by",
					"modified"],
				order_by: "modified desc",
				limit: 200,
			})
			.then((rows) =>
				// several files per document (Document Files table)
				frappe
					.xcall("alantech_erp.alantech.doctype.document.document.get_files", {
						names: rows.map((r) => r.name),
					})
					.then((files) => rows.map((r) => ({ ...r, files: files[r.name] || [] })))
			);
		const mandatory = frappe
			.xcall("alantech_erp.alantech.doctype.document.document.get_mandatory_documents", {
				employee: frm.doc.name,
				include_optional: 1, // e.g. Passport: listed, not mandatory
			})
			.catch(() => []);

		// expiring soon / expired (ClickUp 14yr2e58g46, document_expiry_warning.py)
		const warnings = frappe
			.xcall("alantech_erp.alantech.doctype.document.document_expiry_warning.get_expiry_warnings", {
				reference_doctype: "Employee",
				reference_name: frm.doc.name,
			})
			.catch(() => []);

		Promise.all([documents, mandatory, warnings])
			.then(([rows, required, warned]) => {
				required = required || [];
				const by_name = {};
				(warned || []).forEach((w) => (by_name[w.name] = w));
				rows.forEach((r) => (r.expiry_warning = by_name[r.name] || null));
				$toolbar.find(".alt-doc-count").html(alt_employee_docs.summary(rows, required));
				if (!rows.length && !required.length) {
					$list.html(`<p class="text-muted">${__("No documents uploaded yet.")}</p>`);
					return;
				}
				$list.html(
					alt_employee_docs.expiry_banner(warned || []) +
					alt_employee_docs.table(alt_employee_docs.combine(rows, required))
				);
				$list.find("[data-doc]").on("click", (e) => {
					e.preventDefault();
					frappe.set_route("Form", "Document", $(e.currentTarget).attr("data-doc"));
				});
				$list.find("[data-files]").on("click", (e) => {
					e.preventDefault();
					const row = rows.find((r) => r.name === $(e.currentTarget).attr("data-files"));
					if (row) alt_employee_docs.preview(row.files, `${row.document_type || ""} - ${row.name}`);
				});
				$list.find("[data-upload]").on("click", (e) => {
					e.preventDefault();
					alt_employee_docs.upload(frm, $(e.currentTarget).attr("data-upload"));
				});
				$list.find("[data-review]").on("click", (e) => {
					e.preventDefault();
					const $btn = $(e.currentTarget);
					alt_employee_docs.review(frm, $list, $toolbar, $btn.attr("data-name"), $btn.attr("data-review"));
				});
			})
			.catch(() => $list.html(`<p class="text-muted">${__("Could not load documents.")}</p>`));
	},

	expiry_banner(warned) {
		if (!warned.length) return "";
		const esc = frappe.utils.escape_html;
		const expired = warned.some((w) => w.status === "expired");
		const items = warned
			.map((w) => `<li><a href="#" data-doc="${esc(w.name)}">${esc(w.message)}</a></li>`)
			.join("");
		return `<div class="form-message ${expired ? "red" : "yellow"}"
			style="margin-bottom: var(--margin-sm); border-radius: var(--border-radius);">
			<ul style="margin:0; padding-left:18px;">${items}</ul></div>`;
	},

	summary(rows, required) {
		const count = __("{0} document(s)", [rows.length]);
		required = required.filter((r) => !r.optional);
		if (!required.length) return count;
		const done = required.filter((r) => ["Approved", "Pending Approval"].includes(r.status)).length;
		const colour = done === required.length ? "text-success" : "text-danger";
		return `${count} · <span class="${colour}" style="font-weight:600;">${__(
			"Mandatory documents: {0} of {1} uploaded",
			[done, required.length]
		)}</span>`;
	},

	// Table rows: each mandatory type's documents (or one Missing row), then the other documents.
	// A rejected mandatory type also gets an Upload button.
	combine(rows, required) {
		const out = [];
		const shown = new Set();
		required.forEach((req) => {
			const docs = rows.filter((r) => r.document_type === req.document_type);
			const reupload = req.status === "Rejected";
			const mandatory = !req.optional;
			if (!docs.length) {
				out.push({ document_type: req.document_type, mandatory, missing: true });
				return;
			}
			docs.forEach((d, i) => {
				shown.add(d.name);
				out.push({ ...d, mandatory, reupload: reupload && i === 0 });
			});
		});
		rows.filter((r) => !shown.has(r.name)).forEach((r) => out.push(r));
		return out;
	},

	table(rows) {
		const esc = frappe.utils.escape_html;
		const today = frappe.datetime.get_today();
		const can_upload = frappe.model.can_create("Document");
		// Edit: opens the document's form (same rules there: an employee's edit goes back for approval)
		const edit_btn = (name) =>
			frappe.model.can_write("Document")
				? `<button class="btn btn-default btn-xs" data-doc="${esc(name)}" style="margin-right:4px;">${__("Edit")}</button>`
				: "";
		const upload_btn = (type) =>
			can_upload
				? `<button class="btn btn-primary btn-xs" data-upload="${esc(type)}">${__("Upload")}</button>`
				: "";
		const body = rows
			.map((r) => {
				const type = `${esc(r.document_type || "")}${
					r.mandatory ? ` <span class="text-danger" title="${__("Mandatory")}">*</span>` : ""
				}`;
				if (r.missing) {
					return `<tr>
						<td>${type}</td><td></td><td></td><td></td><td></td>
						<td>${r.mandatory
							? `<span class="indicator-pill red" style="white-space:nowrap;">${__("Missing")}</span>`
							: `<span class="indicator-pill gray" style="white-space:nowrap;">${__("Not Uploaded")}</span>`}</td>
						<td></td>
						<td><span class="text-muted">${__("No file")}</span></td>
						<td style="white-space:nowrap;">${upload_btn(r.document_type)}</td>
					</tr>`;
				}
				const colour = alt_employee_docs.STATUS_COLOURS[r.approval_status] || "gray";
				const status = r.approval_status
					? `<span class="indicator-pill ${colour}" style="white-space:nowrap;">${__(r.approval_status)}</span>`
					: "";
				let expiry = r.expiry_date ? frappe.datetime.str_to_user(r.expiry_date) : "";
				if (r.expiry_date) {
					const days = frappe.datetime.get_day_diff(r.expiry_date, today);
					if (days < 0) expiry = `<span class="text-danger">${expiry}</span>`;
					else if (days <= 30) expiry = `<span class="text-warning">${expiry}</span>`;
				}
				const review = alt_employee_docs.can_review(r)
					? `<button class="btn btn-success btn-xs" data-review="approve" data-name="${esc(r.name)}">${__("Approve")}</button>
						<button class="btn btn-danger btn-xs" data-review="reject" data-name="${esc(r.name)}"
							style="margin-left:4px;">${__("Reject")}</button>`
					: "";
				return `<tr>
					<td>${type}</td>
					<td><a href="#" data-doc="${esc(r.name)}">${esc(r.name)}</a></td>
					<td>${esc(r.card_number || "")}</td>
					<td>${r.issue_date ? frappe.datetime.str_to_user(r.issue_date) : ""}</td>
					<td>${expiry}</td>
					<td>${status}</td>
					<td title="${r.modified ? esc(frappe.datetime.str_to_user(r.modified)) : ""}">${
						r.modified ? frappe.datetime.str_to_user(r.modified, false, true) : ""}</td>
					<td>${r.files.length
						? `<button class="btn btn-default btn-xs" data-files="${esc(r.name)}">${r.files.length > 1 ? __("View ({0})", [r.files.length]) : __("View")
						}</button>`
						: `<span class="text-muted">${__("No file")}</span>`
					}</td>
					<td style="white-space:nowrap;">${edit_btn(r.name)}${review}${r.reupload ? upload_btn(r.document_type) : ""}</td>
				</tr>`;
			})
			.join("");
		return `<table class="table table-bordered table-hover" style="margin: 0;">
			<thead><tr>
				<th>${__("Document Type")}</th><th>${__("Document")}</th><th>${__("Number")}</th>
				<th>${__("Issue Date")}</th><th>${__("Expiry Date")}</th><th>${__("Status")}</th>
				<th>${__("Last Updated")}</th><th>${__("File")}</th><th>${__("Action")}</th>
			</tr></thead>
			<tbody>${body}</tbody>
		</table>
		<p class="text-muted small" style="margin-top: var(--margin-xs);">${__("* Mandatory at joining")}</p>`;
	},

	// HR Manager may approve/reject pending documents they did not submit themselves
	// (the server checks the same rules again in check_can_review)
	can_review(r) {
		return (
			r.approval_status === "Pending Approval" &&
			frappe.user.has_role("HR Manager") &&
			r.submitted_by !== frappe.session.user
		);
	},

	review(frm, $list, $toolbar, name, action) {
		const run = (reason) =>
			frappe
				.call({
					method: "alantech_erp.alantech.doctype.document.document.review_document",
					args: { name, action, reason },
					freeze: true,
				})
				.then(() => {
					frappe.show_alert({
						message: action === "approve" ? __("Document approved") : __("Document rejected"),
						indicator: action === "approve" ? "green" : "red",
					});
					alt_employee_docs.load(frm, $list, $toolbar);
				});

		if (action === "approve") {
			frappe.confirm(__("Approve document {0}?", [name]), () => run());
		} else {
			frappe.prompt(
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for rejection"), reqd: 1 },
				(values) => run(values.reason),
				__("Reject Document"),
				__("Reject")
			);
		}
	},

	// Show the document's files: images and PDFs inline, anything else as a download link.
	// With several files, a button per file switches between them.
	preview(files, title) {
		const esc = frappe.utils.escape_html;
		const valid = (files || []).filter((f) => /^(\/files\/|\/private\/files\/|https?:\/\/)/i.test(f.file || ""));
		if (!valid.length) {
			frappe.msgprint(__("This attachment cannot be previewed."));
			return;
		}
		let current = valid[0];

		const dialog = new frappe.ui.Dialog({
			title: esc(title || __("Document File")),
			size: "large",
			fields: [{ fieldname: "preview", fieldtype: "HTML" }],
			primary_action_label: __("Open in New Tab"),
			primary_action: () => window.open(encodeURI(current.file), "_blank"),
		});
		const $wrapper = dialog.fields_dict.preview.$wrapper;
		const $switcher = $(`<div style="margin-bottom:var(--margin-sm);"></div>`).appendTo($wrapper);
		const $body = $(`<div></div>`).appendTo($wrapper);
		const label = (f, i) => f.description || __("File {0}", [i + 1]);

		const show = (index) => {
			current = valid[index];
			const url = encodeURI(current.file);
			const ext = (current.file.split("?")[0].split(".").pop() || "").toLowerCase();
			let body;
			if (["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"].includes(ext)) {
				body = `<div style="text-align:center;"><img src="${url}" alt="${esc(label(current, index))}"
					style="max-width:100%; max-height:70vh; border-radius:var(--border-radius);"></div>`;
			} else if (ext === "pdf") {
				body = `<iframe src="${url}" style="width:100%; height:70vh; border:0;"></iframe>`;
			} else {
				body = `<p>${__("Preview is not available for this file type.")}</p>`;
			}
			$body.html(
				`${body}<p class="text-muted small" style="margin-top:var(--margin-sm);">
					<a href="${url}" target="_blank" download>${__("Download")}</a> · ${esc(current.file.split("/").pop())}
				</p>`
			);
			$switcher.find("button").each((i, btn) => $(btn).toggleClass("btn-primary", i === index));
		};

		if (valid.length > 1) {
			valid.forEach((f, i) => {
				$(`<button class="btn btn-default btn-xs" style="margin:0 4px 4px 0;">${esc(label(f, i))}</button>`)
					.on("click", () => show(i))
					.appendTo($switcher);
			});
		}
		show(0);
		dialog.show();
	},
};

// New employee: fields needed to create it, marked mandatory. The server checks the same list
// (employee_validation.REQUIRED_ON_CREATE); existing employees are not affected.
// Department and Reports To are filled from the designation as soon as it is picked.
const ALT_EMPLOYEE_REQUIRED = [
	"first_name", "gender", "date_of_birth", "date_of_joining", "company", "status",
	"department", "designation", "branch", "employment_type", "cell_number",
	"default_shift", "grade",
];
const ALT_TOP_DESIGNATION = "Managing Director"; // reports to no one (org_structure.TOP_DESIGNATION)

frappe.ui.form.on("Employee", {
	setup() {
		alt_employee_required.merge_email_in_missing_fields();
		alt_inline_mandatory.install();
	},
	refresh(frm) {
		alt_employee_required.toggle(frm);
		alt_inline_mandatory.on_load(frm);
	},
	designation(frm) {
		alt_employee_required.toggle(frm);
		alt_employee_required.fill_from_designation(frm, true);
	},
	company(frm) {
		alt_employee_required.fill_from_designation(frm, false);
	},
	company_email(frm) {
		alt_employee_required.toggle_email(frm);
	},
	salutation(frm) {
		alt_salutation_in_first_name(frm);
	},
	// Exit: Relieving Date today or earlier -> Left on save (setup/employee_exit.py; also daily
	// for a future date). Status is read-only on the form, so only a notice here.
	relieving_date(frm) {
		const date = frm.doc.relieving_date;
		if (!date || frm.doc.status === "Left") return;
		const reached = frappe.datetime.get_diff(date, frappe.datetime.get_today()) <= 0;
		frappe.show_alert({
			message: reached
				? __("Status becomes Left when you save.")
				: __("Status becomes Left on {0}.", [frappe.datetime.str_to_user(date)]),
			indicator: reached ? "orange" : "blue",
		});
	},
	personal_email(frm) {
		alt_employee_required.toggle_email(frm);
	},
});

// On save, missing mandatory fields are shown under each field ("Department is required.") instead
// of Frappe's "Missing Fields" dialog. Frappe still blocks the save and moves to the first one.
// The dialog is still shown when a missing field cannot be seen on the form (a hidden tab, a
// child-table row), so nothing is silently blocked.
const ALT_EMAILS = ["company_email", "personal_email"];

const alt_inline_mandatory = {
	install() {
		const inner = frappe.ui.form.check_mandatory;
		if (inner.__alt_inline_mandatory) return;
		const wrapped = function (frm) {
			if (!frm || frm.doctype !== "Employee") return inner.apply(this, arguments);
			alt_inline_mandatory.clear(frm);
			// editing a saved employee: saved with whatever is filled in, mandatory fields still
			// empty included (the server does not check them on edit either, employee_validation.py)
			if (!frm.is_new()) return true;
			const missing = alt_inline_mandatory.missing(frm);

			const msgprint = frappe.msgprint;
			let dialog = null;
			frappe.msgprint = function (opts) {
				if (opts && opts.title === __("Missing Fields")) {
					dialog = opts;
					return;
				}
				return msgprint.apply(this, arguments);
			};
			let ok;
			try {
				ok = inner.apply(this, arguments);
			} finally {
				frappe.msgprint = msgprint;
			}
			if (ok || !dialog) return ok;

			const lines = (dialog.message.match(/<li>/g) || []).length;
			const shown = alt_inline_mandatory.show(frm, missing);
			if (!missing.length || shown < missing.length || lines > alt_inline_mandatory.lines(missing)) {
				msgprint(dialog);
			} else {
				// the fields can be on more than one tab
				frappe.show_alert({ message: __("Please fill in the fields marked in red."), indicator: "red" });
			}
			return ok;
		};
		// the email merge (alt_employee_required) checks this flag before wrapping again
		wrapped.__alt_employee_email = true;
		wrapped.__alt_inline_mandatory = true;
		frappe.ui.form.check_mandatory = wrapped;

		frappe.model.on("Employee", "*", (fieldname, value, doc) => {
			const frm = cur_frm;
			if (!frm || frm.doc !== doc || !value) return;
			(ALT_EMAILS.includes(fieldname) ? ALT_EMAILS : [fieldname]).forEach((f) =>
				alt_inline_mandatory.clear(frm, f)
			);
		});
		this.add_style();
	},

	// No field is marked when a form opens: a new employee is marked on Save only, a saved one
	// never (it is saved even with mandatory fields still empty).
	on_load(frm) {
		// Frappe reuses the form's fields for New Employee: drop the marks the employee opened
		// before left behind, so the new form starts clean. Frappe's own red "missing" mark too:
		// it never sets one while a form loads, so on a new form any is left over.
		if (frm.is_new()) {
			this.clear(frm);
			// all three: Frappe's set_invalid puts has-error back while has-error-mandatory is set
			$(frm.wrapper)
				.find(".frappe-control:is(.has-error, .has-error-mandatory, .has-error-invalid)")
				.removeClass("has-error has-error-mandatory has-error-invalid");
			return;
		}
		// a saved employee is not marked: it is saved even with mandatory fields still empty
		this.clear(frm);
	},

	// mandatory fields of the employee that are empty, in form order
	missing(frm) {
		return frm.meta.fields
			.filter((meta_df) => !frappe.model.no_value_type.includes(meta_df.fieldtype))
			.filter((meta_df) => {
				const df = frappe.meta.get_docfield("Employee", meta_df.fieldname, frm.docname) || meta_df;
				return this.is_mandatory(frm, df) && !frappe.model.has_value("Employee", frm.docname, df.fieldname);
			})
			.map((df) => df.fieldname);
	},

	is_mandatory(frm, df) {
		const expr = df.mandatory_depends_on;
		if (!expr) return !!df.reqd;
		if (typeof expr === "string" && expr.startsWith("eval:")) {
			try {
				return !!frappe.utils.eval(expr.substr(5), { doc: frm.doc, parent: frm.doc });
			} catch (e) {
				return false;
			}
		}
		return !!frm.doc[expr];
	},

	// the dialog has one line for both emails
	lines(missing) {
		const emails = missing.filter((f) => ALT_EMAILS.includes(f)).length;
		return missing.length - (emails > 1 ? emails - 1 : 0);
	},

	// returns how many of the fields could be marked on the form
	show(frm, fieldnames) {
		let shown = 0;
		const both_emails = ALT_EMAILS.every((f) => fieldnames.includes(f));
		fieldnames.forEach((fieldname) => {
			const control = frm.fields_dict[fieldname];
			if (!control || !this.visible(control)) {
				// the other email is enough when this one is hidden
				if (both_emails && ALT_EMAILS.includes(fieldname)) shown++;
				return;
			}
			const message =
				both_emails && ALT_EMAILS.includes(fieldname)
					? __("Enter a Company Email or a Personal Email.")
					: __("{0} is required.", [__(control.df.label, null, "Employee")]);
			control.$wrapper.addClass("has-error alt-has-error");
			// every field of this section keeps room for an error line, so rows stay aligned
			control.$wrapper.closest(".form-section").addClass("alt-reserve-errors");
			const $error = $('<div class="alt-inline-error"></div>').text(message);
			const $input = control.$wrapper.find(".control-input").first();
			$input.length ? $input.after($error) : control.$wrapper.append($error);
			shown++;
		});
		return shown;
	},

	visible(control) {
		const df = control.df || {};
		if (df.hidden || df.hidden_due_to_dependency) return false;
		return !control.$wrapper.closest(".hide-control, .tab-pane.hide, .hide").length;
	},

	clear(frm, fieldname) {
		const $scope = fieldname
			? frm.fields_dict[fieldname]?.$wrapper || $()
			: $(frm.wrapper).find(".alt-has-error");
		$scope.removeClass("has-error alt-has-error").find(".alt-inline-error").remove();
		$(frm.wrapper)
			.find(".alt-reserve-errors")
			.filter((i, section) => !$(section).find(".alt-has-error").length)
			.removeClass("alt-reserve-errors");
	},

	add_style() {
		if (document.getElementById("alt-inline-mandatory-style")) return;
		$("<style id='alt-inline-mandatory-style'>")
			.text(
				`
.alt-inline-error {
	color: var(--red-600, #e03636); font-size: var(--text-sm, 12px);
	height: 18px; line-height: 18px; margin-top: 4px;
	white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* a section showing errors: fields without one get the same empty line, rows stay aligned */
.alt-reserve-errors .frappe-control:not(.alt-has-error) .control-input-wrapper::after {
	content: ""; display: block; height: 22px;
}
.frappe-control.alt-has-error select,
.frappe-control.alt-has-error textarea,
.frappe-control.alt-has-error .ql-container,
.frappe-control.alt-has-error .control-input > .form-control { border: 1px solid var(--error-border); }
`
			)
			.appendTo(document.head);
	},
};

const alt_employee_required = {
	toggle(frm) {
		// a new employee needs only these to be created (employee_validation.ALWAYS_ON_CREATE);
		// the rest is marked required once the employee is saved
		ALT_EMPLOYEE_REQUIRED.forEach((field) =>
			frm.toggle_reqd(field, !frm.is_new() || ["first_name", "gender", "date_of_joining"].includes(field))
		);
		if (frm.doc.designation === ALT_TOP_DESIGNATION) frm.toggle_reqd("reports_to", false);
		const hint = "";
		["company_email", "personal_email"].forEach((field) => frm.set_df_property(field, "description", hint));
		alt_employee_required.toggle_email(frm);
	},

	// One email is enough: both are mandatory while both are empty, so Frappe's own check on save
	// lists them with the other missing fields ("Company Email is required.")
	toggle_email(frm) {
		const fields = ["company_email", "personal_email"];
		const none = !frm.is_new() && fields.every((field) => !(frm.doc[field] || "").trim());
		fields.forEach((field) => frm.toggle_reqd(field, none));
	},

	// On save, Frappe's "Missing Fields" list shows one line for the two emails:
	// "Company Email or Personal Email is required." (labels are put back right after the check)
	merge_email_in_missing_fields() {
		const check_mandatory = frappe.ui.form.check_mandatory;
		if (check_mandatory.__alt_employee_email) return;
		frappe.ui.form.check_mandatory = function (frm) {
			// the field copies check_mandatory reads (same ones frm.toggle_reqd changes)
			const get = (field) => frappe.meta.get_docfield("Employee", field, frm.docname);
			const company = frm.doctype === "Employee" && get("company_email");
			const personal = company && get("personal_email");
			if (!personal || !company.reqd) return check_mandatory.apply(this, arguments);
			const label = company.label;
			company.label = __("Company Email or Personal Email");
			personal.reqd = 0;
			try {
				return check_mandatory.apply(this, arguments);
			} finally {
				company.label = label;
				alt_employee_required.toggle_email(frm);
				frm.refresh_field("company_email");
			}
		};
		frappe.ui.form.check_mandatory.__alt_employee_email = true;
	},

	// Department and Reports To from the designation (org_structure.designation_defaults, the same
	// ones the server fills on save). On a Designation change (ClickUp 14yr2e58fq1) they follow the
	// new designation, also when already filled and on saved employees: Reports To is the new
	// designation's manager (none for the Managing Director). A value the form itself filled from
	// the previous designation is cleared when the new one has no rule; one typed by hand is kept
	// then. On a Company change only empty fields are filled.
	fill_from_designation(frm, designation_changed) {
		const { designation, company } = frm.doc;
		if (!designation) return;
		if (!designation_changed && (!frm.is_new() || (frm.doc.department && frm.doc.reports_to))) return;
		const auto = (frm._alt_auto_from_designation ||= {});
		frappe
			.xcall("alantech_erp.org_structure.designation_defaults", {
				designation,
				company,
				employee: frm.is_new() ? null : frm.doc.name,
			})
			.then((r) => {
				if (frm.doc.designation !== designation) return; // changed again meanwhile
				// `always`: a new rule replaces even a value typed by hand (Reports To, per the
				// task); otherwise only an empty field or one this form filled is replaced.
				const apply = (field, value, always) => {
					const current = frm.doc[field] || null;
					const ours = Boolean(current) && current === auto[field];
					let next = current;
					if (value && (!current || ours || (designation_changed && always))) next = value;
					else if (!value && designation_changed && ours) next = null;
					if (next === current) return;
					auto[field] = next;
					frm.set_value(field, next);
				};
				apply("department", r.department, false);
				apply("reports_to", r.is_top ? null : r.reports_to, true);
				// promoted to Managing Director: reports to no one, also when typed by hand
				if (designation_changed && r.is_top && frm.doc.reports_to) frm.set_value("reports_to", null);
			});
	},
};

// Required fields still empty on a saved employee, shown in the same orange banner as the payroll list
const alt_missing_required = (frm) => {
	if (frm.is_new()) return [];
	const blank = (value) => !(value && String(value).trim());
	const label = (field) => (frm.fields_dict[field] && frm.fields_dict[field].df.label) || field;
	const missing = ALT_EMPLOYEE_REQUIRED.filter(
		(field) =>
			blank(frm.doc[field]) && !(field === "reports_to" && frm.doc.designation === ALT_TOP_DESIGNATION)
	).map(label);
	if (blank(frm.doc.company_email) && blank(frm.doc.personal_email)) {
		missing.push(__("Company Email or Personal Email"));
	}
	return missing;
};

// Banner at the top of a saved employee (ClickUp 14yr2e57mhp): "Required: ..." (alt_missing_required)
// and, for an active employee, "Needed before the first payroll: ...". Salary Structure Assignment /
// Payroll Entry are refused without the payroll fields (setup/employee_payroll_fields.py, which also
// decides that list: its rules are fetched once and applied here to the values on the form).
// Both lists are worked out from the form's current values, on refresh and after every change to any
// field, so a field leaves the banner as soon as it is filled and comes back when it is cleared,
// without a save. globalTabDesign.js (alantech_branding) draws the chips, tab counts and readiness
// from this intro.
const alt_employee_banner = {
	rules: null, // employee_payroll_fields.get_payroll_rules, once per session
	rules_call: null,

	load_rules() {
		if (this.rules) return Promise.resolve(this.rules);
		this.rules_call ||= frappe
			.xcall("alantech_erp.setup.employee_payroll_fields.get_payroll_rules")
			.then((rules) => (this.rules = rules))
			.catch(() => {
				this.rules_call = null; // try again on the next refresh
				return null;
			});
		return this.rules_call;
	},

	// the same list as employee_payroll_fields.missing_payroll_fields, from frm.doc
	missing_payroll(frm) {
		const rules = this.rules;
		if (!rules || frm.is_new() || frm.doc.status !== "Active") return [];
		const doc = frm.doc;
		const filled = (field) => !!String(doc[field] ?? "").trim();
		const label = (field) =>
			__(frm.fields_dict[field]?.df.label || frappe.meta.get_label("Employee", field) || field, null, "Employee");
		const fields = [...rules.required];
		if (doc.salary_mode === rules.bank_salary_mode) fields.push(...rules.bank_required);
		if (doc.employment_type === rules.contract_employment_type) fields.push(...rules.contract_required);
		const missing = fields.filter((field) => !filled(field)).map(label);
		if (doc.salary_mode === rules.bank_salary_mode && !rules.ifsc_fields.some(filled)) {
			missing.push(rules.ifsc_label);
		}
		return missing;
	},

	render(frm) {
		if (!frm || frm.doctype !== "Employee" || !frm.doc) return;
		const esc = (list) => list.map((label) => frappe.utils.escape_html(label)).join(", ");
		const required = alt_missing_required(frm);
		const payroll = this.missing_payroll(frm);
		const lines = [];
		if (required.length) lines.push(__("Required: {0}", [esc(required)]));
		if (payroll.length) lines.push(__("Needed before the first payroll: {0}", [esc(payroll)]));
		const intro = lines.join("<br>");
		// unchanged: nothing to redraw (every keystroke comes through here)
		if (frm._alt_banner_intro === intro && frm._alt_banner_doc === frm.docname) return;
		frm._alt_banner_intro = intro;
		frm._alt_banner_doc = frm.docname;
		frm.set_intro(intro, intro ? "orange" : undefined);
	},

	// frm._alt_readiness_pending: the intro is about to change (payroll rules loading, or a field
	// change waiting for the debounce). globalTabDesign.js (alantech_branding) keeps the readiness
	// ring on its last correct number meanwhile, and redraws on the set_intro that follows.
	settle(frm) {
		frm._alt_readiness_pending = false;
		frm._alt_banner_intro = null; // set_intro even when unchanged: the ring redraws on it
		this.render(frm);
	},

	refresh(frm) {
		frm._alt_banner_intro = null; // set_intro("") elsewhere on refresh: always draw again
		if (!this.rules && !frm.is_new()) {
			frm._alt_readiness_pending = true;
			this.render(frm);
			this.load_rules().then(() => this.settle(frm));
		} else {
			frm._alt_readiness_pending = false;
			this.render(frm);
		}
	},

	// any field of the open employee: one update once the typing settles
	install() {
		if (this.installed) return;
		this.installed = true;
		const update = frappe.utils.debounce(() => {
			const frm = window.cur_frm;
			if (frm && frm.doctype === "Employee") this.settle(frm);
		}, 150);
		frappe.model.on("Employee", "*", (fieldname, value, doc) => {
			const frm = window.cur_frm;
			if (frm && frm.doctype === doc.doctype && frm.docname === doc.name) {
				frm._alt_readiness_pending = true;
				update();
			}
		});
	},
};

frappe.ui.form.on("Employee", {
	setup() {
		alt_employee_banner.install();
	},
	refresh(frm) {
		alt_employee_banner.refresh(frm);
	},
});

// Nationality (Citizen) is asked after creation, not to create the employee (ClickUp 14yr2e57r7h).
// It is shown as required on a saved employee only (setup/employee_nationality.py).
frappe.ui.form.on("Employee", {
	refresh(frm) {
		frm.toggle_reqd("alt_nationality", !frm.is_new());
	},
});

// Minimum age: 18 on the Date of Joining (today when blank). Shown under Date of Birth as soon as
// either date is entered; the save is refused by employee_validation.validate_minimum_age.
const ALT_MINIMUM_AGE = 18;
frappe.ui.form.on("Employee", {
	date_of_birth: (frm) => alt_check_minimum_age(frm),
	date_of_joining: (frm) => alt_check_minimum_age(frm),
});

function alt_check_minimum_age(frm) {
	const { date_of_birth: dob, date_of_joining: doj } = frm.doc;
	let note = "";
	if (dob) {
		const on = doj || frappe.datetime.get_today();
		const age = Math.max(moment(on).diff(moment(dob), "years"), 0);
		if (age < ALT_MINIMUM_AGE) {
			note = `<span class="text-danger">${__(
				"Must be at least {0} years old on the Date of Joining (now {1}).",
				[ALT_MINIMUM_AGE, age]
			)}</span>`;
		}
	}
	frm.set_df_property("date_of_birth", "description", note);
}

// PAN Number in capitals while typing (ClickUp 14yr2e57r7k); the server upper-cases it too
// (employee_nationality.validate_indian_ids).
frappe.ui.form.on("Employee", {
	refresh(frm) {
		const $input = frm.get_field("pan_number")?.$input;
		if (!$input || $input.data("alt-uppercase")) return;
		$input.data("alt-uppercase", true);
		$input.css("text-transform", "uppercase");
		$input.on("input", function () {
			const upper = this.value.toUpperCase();
			if (this.value === upper) return;
			const { selectionStart: start, selectionEnd: end } = this;
			this.value = upper;
			this.setSelectionRange(start, end);
		});
	},
	pan_number(frm) {
		const upper = (frm.doc.pan_number || "").toUpperCase();
		if (frm.doc.pan_number && frm.doc.pan_number !== upper) frm.set_value("pan_number", upper);
	},
});

// Passport Number (Personal tab): capitals, no spaces, checked while typing with the same rules as
// the Passport documents (document_number.passport_rules): Indian Passport (A1234567) for Indian
// nationals, else 6-9 letters / digits. The server checks it again, and that it is not another
// employee's (employee_nationality.validate_passport); it is kept equal to the Passport documents.
const alt_passport = {
	error(frm, value) {
		const number = (value || "").replace(/[\s\-./]/g, "").toUpperCase();
		if (!number) return null;
		const indian = frm.doc.alt_nationality === "India";
		const ok = indian ? /^[A-Z][1-9][0-9]{6}$/.test(number) : /^(?=[A-Z0-9]*[0-9])[A-Z0-9]{6,9}$/.test(number);
		if (ok) return null;
		const bold = (v) => `<strong>${frappe.utils.escape_html(v)}</strong>`;
		return indian
			? __("{0} is not a valid Indian passport number. It should look like {1}.", [bold(number), bold("A1234567")])
			: __("{0} is not a valid passport number: 6 to 9 letters and digits, e.g. {1}.", [bold(number), bold("A1234567")]);
	},
	show(frm, value) {
		const field = frm.get_field("passport_number");
		if (!field) return;
		const error = alt_passport.error(frm, value);
		field.df.invalid = !!error;
		field.set_invalid?.();
		field.set_description(
			error
				? `<span class="text-danger">${error}</span>`
				: frm.doc.alt_nationality === "India"
				? __("Format: {0}", ["A1234567"])
				: ""
		);
	},
	bind(frm) {
		const $input = frm.get_field("passport_number")?.$input;
		if (!$input || $input.data("alt-passport")) return;
		$input.data("alt-passport", true);
		$input.css("text-transform", "uppercase");
		$input.on("input", function () {
			const clean = this.value.replace(/[\s\-./]/g, "").toUpperCase();
			if (this.value !== clean) {
				const pos = this.value.slice(0, this.selectionStart).replace(/[\s\-./]/g, "").length;
				this.value = clean;
				this.setSelectionRange(pos, pos);
			}
			alt_passport.show(frm, clean);
		});
	},
};

frappe.ui.form.on("Employee", {
	refresh(frm) {
		alt_passport.bind(frm);
		alt_passport.show(frm, frm.doc.passport_number);
	},
	alt_nationality: (frm) => alt_passport.show(frm, frm.doc.passport_number),
	passport_number(frm) {
		const clean = (frm.doc.passport_number || "").replace(/[\s\-./]/g, "").toUpperCase();
		if (frm.doc.passport_number && clean !== frm.doc.passport_number) {
			frm.set_value("passport_number", clean);
			return;
		}
		alt_passport.show(frm, clean);
	},
	validate(frm) {
		const error = alt_passport.error(frm, frm.doc.passport_number);
		if (error) frappe.throw({ title: __("Invalid Passport Number"), message: error, indicator: "red" });
		const { date_of_issue: issued, valid_upto: valid } = frm.doc;
		if (issued && valid && valid <= issued) {
			frappe.throw({
				title: __("Invalid Valid Up To"),
				message: __("Passport Valid Up To must be after the Date of Issue."),
				indicator: "red",
			});
		}
	},
});

// Aadhaar Number in groups of four while typing ("2345 6789 0124"), the way it is stored on the
// Employee and the Aadhaar documents (employee_nationality.format_aadhaar).
function alt_format_aadhaar(value) {
	const digits = (value || "").replace(/\D/g, "").slice(0, 12);
	return digits.replace(/(\d{4})(?=\d)/g, "$1 ");
}

// Emirates ID Number hyphenated while typing ("784-1990-1234567-6"), the way it is stored on the
// Employee and the Emirates ID documents (employee_nationality.format_emirates_id); digits only
// or with hyphens are both accepted (ClickUp 14yr2e5945a).
function alt_format_emirates_id(value) {
	const digits = (value || "").replace(/\D/g, "").slice(0, 15);
	return [digits.slice(0, 3), digits.slice(3, 7), digits.slice(7, 14), digits.slice(14)].filter(Boolean).join("-");
}

// fieldname -> [formatter, number of digits]
const ALT_ID_FORMATS = {
	alt_aadhaar_number: [alt_format_aadhaar, 12],
	alt_emirates_id: [alt_format_emirates_id, 15],
};

// Formats the number in the input box while typing, keeping the cursor after the same digit.
// Aadhaar shows for India and Emirates ID for the UAE only (depends_on, employee_nationality.py),
// so Frappe may build the input only once Nationality shows the field: bound on refresh and again
// on a Nationality change.
function alt_bind_id_inputs(frm) {
	Object.entries(ALT_ID_FORMATS).forEach(([fieldname, [format]]) => {
		const $input = frm.get_field(fieldname)?.$input;
		if (!$input || $input.data("alt-id-format")) return;
		$input.data("alt-id-format", true);
		$input.attr("inputmode", "numeric");
		$input.on("input", function () {
			const formatted = format(this.value);
			if (this.value === formatted) return;
			const digits_before = this.value.slice(0, this.selectionStart).replace(/\D/g, "").length;
			this.value = formatted;
			let pos = 0;
			for (let seen = 0; pos < formatted.length && seen < digits_before; pos++) {
				if (/\d/.test(formatted[pos])) seen++;
			}
			this.setSelectionRange(pos, pos);
		});
	});
}

// a value set by a script or pasted in full: stored the formatted way
function alt_format_id_value(frm, fieldname) {
	const [format, length] = ALT_ID_FORMATS[fieldname];
	const value = frm.doc[fieldname] || "";
	const formatted = format(value);
	if (value && value.replace(/\D/g, "").length === length && /^[\d\s\-./]+$/.test(value) && formatted !== value) {
		frm.set_value(fieldname, formatted);
	}
}

frappe.ui.form.on("Employee", {
	refresh: (frm) => alt_bind_id_inputs(frm),
	// after Frappe has shown the field of the new Nationality
	alt_nationality: (frm) => setTimeout(() => alt_bind_id_inputs(frm), 0),
	alt_aadhaar_number: (frm) => alt_format_id_value(frm, "alt_aadhaar_number"),
	alt_emirates_id: (frm) => alt_format_id_value(frm, "alt_emirates_id"),
});

// Notice Period tab (ClickUp 14yr2e57r71): the employee's Employee Notice Period, created with the
// employee (company policy default, HR Settings > Default Notice Period (Days)).
const alt_notice_period = {
	render(frm) {
		const field = frm.fields_dict.alt_notice_period_html;
		if (!field) return;
		const $wrapper = $(field.wrapper).empty();
		if (frm.is_new()) {
			$wrapper.html(
				`<p class="text-muted">${__(
					"The notice period is created when the employee is saved (company policy: HR Settings > Default Notice Period)."
				)}</p>`
			);
			return;
		}
		frappe
			.xcall(
				"alantech_erp.alantech.doctype.employee_notice_period.employee_notice_period.get_notice_period",
				{ employee: frm.doc.name }
			)
			.then((r) => {
				if (!r) {
					$wrapper.html(`<p class="text-muted">${__("No notice period yet. Save the employee to create it.")}</p>`);
					return;
				}
				const esc = frappe.utils.escape_html;
				const row = (label, value) => `
					<div class="col-sm-4" style="margin-bottom: var(--margin-md);">
						<div class="text-muted small">${label}</div>
						<div class="bold">${value}</div>
					</div>`;
				const can_edit = frappe.model.can_write("Employee Notice Period");
				$wrapper.html(`
					<div class="row">
						${row(__("Notice Days"), __("{0} days", [r.notice_days]))}
						${row(__("Effective From"), r.effective_from ? frappe.datetime.str_to_user(r.effective_from) : "-")}
						${row(__("Source"), esc(__(r.source || "")))}
					</div>
					${r.remarks ? `<p class="text-muted">${esc(r.remarks)}</p>` : ""}
					${
						// HR only: an employee just reads the details here (their record is read-only)
						can_edit
							? `<button class="btn btn-default btn-xs alt-notice-open">${__("Edit Notice Period")}</button>`
							: ""
					}`);
				$wrapper
					.find(".alt-notice-open")
					.on("click", () => frappe.set_route("Form", "Employee Notice Period", r.name));
			});
	},
};

// Reports To lists managers only (ClickUp 14yr2e57t0m): employees whose user has a Manager role or
// Leave Approver (setup/reports_to.py, which also checks it on save). Replaces ERPNext's query.
frappe.ui.form.on("Employee", {
	refresh(frm) {
		frm.set_query("reports_to", () => ({
			query: "alantech_erp.setup.reports_to.reports_to_query",
			filters: [
				["status", "=", "Active"],
				["name", "!=", frm.doc.name],
			],
		}));
		frm.set_df_property(
			"reports_to",
			"description",
			__("Managers only: employees whose user has a Manager role or Leave Approver.")
		);
	},
});

// Personal > Address: Current Address and Permanent Address side by side (setup/employee_address.py).
// The fields are labelled "Current City", "Permanent City" ... for Data Import and reports; under the
// column headings the form shows the short label. State: a list for India, as on Address.
const alt_address = {
	KINDS: { current: __("Current Address"), permanent: __("Permanent Address") },
	PARTS: { country: __("Country"), state: __("State"), city: __("City"), zip_code: __("ZIP Code") },

	setup(frm) {
		Object.entries(this.KINDS).forEach(([kind, heading]) => {
			const $column = $(frm.get_field(`${kind}_address`)?.wrapper).closest(".form-column");
			if ($column.length && !$column.children(".column-label").length) {
				$("<div class='column-label'>").text(heading).prependTo($column);
			}
			// "Current Address Is" / "Permanent Address Is" first, above the Address; moved in the page, not
			// by CSS order, so that Tab follows what is shown
			const $type = $(frm.get_field(`${kind}_accommodation_type`)?.wrapper);
			if ($type.index() > 0) $column.children("form").prepend($type);
			const set_label = (fieldname, label) => {
				frm.set_df_property(fieldname, "label", label);
				const field = frm.get_field(fieldname);
				const select = ["Link", "Autocomplete"].includes(field?.df.fieldtype);
				// on the input: it is drawn already, with the long label in its placeholder
				field?.$input?.attr("placeholder", select ? __("Select {0}", [label]) : __("Enter {0}", [label]));
			};
			set_label(`${kind}_address`, __("Address"));
			Object.entries(this.PARTS).forEach(([part, label]) => set_label(`alt_${kind}_${part}`, label));
			this.set_states(frm, kind);
		});
	},

	set_states(frm, kind) {
		const india = frm.doc[`alt_${kind}_country`] === "India";
		const states = (india && frappe.boot.india_state_options) || [];
		frm.get_field(`alt_${kind}_state`)?.set_data?.(states);
		return states;
	},

	// India chosen after a state of another country was entered: pick the state again
	country_changed(frm, kind) {
		const states = this.set_states(frm, kind);
		const state = frm.doc[`alt_${kind}_state`];
		if (state && states.length && !states.includes(state)) frm.set_value(`alt_${kind}_state`, "");
	},
};

frappe.ui.form.on("Employee", {
	refresh: (frm) => alt_address.setup(frm),
	alt_current_country: (frm) => alt_address.country_changed(frm, "current"),
	alt_permanent_country: (frm) => alt_address.country_changed(frm, "permanent"),
});

// Salary: "Create Salary Structure" without a Salary Structure Assignment, "View Salary Structure"
// with one, a draft or future-dated one included (ClickUp 14yr2e586v5 / 14yr2e59bna,
// setup/salary_structure_button.py). Checked again on every refresh, when the form is shown again,
// and when an assignment of this employee is saved, submitted, cancelled or deleted. Create and View open the popups below (ClickUp 14yr2e586v6 / v8).
const ALT_SALARY_BUTTONS = [__("Create Salary Structure"), __("View Salary Structure")];
const ALT_SALARY_EVENT = "alt_salary_structure_assignment_changed";

function alt_salary_button(frm) {
	if (frm.is_new()) return;
	const token = (frm._alt_salary_token = (frm._alt_salary_token || 0) + 1);
	frappe
		.xcall("alantech_erp.setup.salary_structure_button.get_salary_structure_button", {
			employee: frm.doc.name,
		})
		.then((state) => {
			if (token !== frm._alt_salary_token || !state) return; // a newer check is running
			ALT_SALARY_BUTTONS.forEach((label) => frm.remove_custom_button(label));
			if (state.action === "view") {
				frm.add_custom_button(ALT_SALARY_BUTTONS[1], () => alt_open_salary_structure(frm, state));
			} else if (state.action === "create") {
				frm.add_custom_button(ALT_SALARY_BUTTONS[0], () => alt_create_salary_structure(frm));
			}
			alt_salary_from_list(frm, state);
		});
}

// Employee list row menu "Create Salary Structure" (employee_list.js, ClickUp 14yr2e5964a): opens
// this form and runs the button here, so the payroll fields are checked before the popup.
function alt_salary_from_list(frm, state) {
	if (frappe.alt_salary_intent !== frm.doc.name) return;
	delete frappe.alt_salary_intent;
	if (state.action === "create") {
		alt_create_salary_structure(frm);
	} else if (state.action === "view") {
		frappe.show_alert({
			message: __("{0} already has an active salary structure.", [frappe.utils.escape_html(frm.doc.employee_name || frm.doc.name)]),
			indicator: "blue",
		});
		alt_open_salary_structure(frm, state);
	}
}

// View Salary Structure (ClickUp 14yr2e59bna): the active assignment in the View popup; with only a
// draft or a future-dated one, that assignment's record (submit the draft there)
function alt_open_salary_structure(frm, state) {
	if (state.assignment) {
		alt_view_salary_structure(frm);
	} else if (state.pending) {
		if (!state.pending.docstatus) {
			frappe.show_alert({ message: __("The salary structure is still a draft. Submit it to make it active."), indicator: "orange" });
		} else {
			frappe.show_alert({
				message: __("The salary structure starts on {0}.", [frappe.datetime.str_to_user(state.pending.from_date)]),
				indicator: "blue",
			});
		}
		frappe.set_route("Form", "Salary Structure Assignment", state.pending.name);
	}
}

frappe.ui.form.on("Employee", {
	setup(frm) {
		frappe.realtime.on(ALT_SALARY_EVENT, ({ employee } = {}) => {
			if (employee && employee === frm.doc?.name) alt_salary_button(frm);
		});
		// back on the form after creating the assignment elsewhere
		// (frappe.container triggers "show" on the form's own page, frm.wrapper)
		$(frm.wrapper).on("show", () => frm.doc && alt_salary_button(frm));
	},
	refresh(frm) {
		alt_salary_button(frm);
	},
});

// Create Salary Structure popup (ClickUp 14yr2e586v6, setup/salary_structure_popup.py): Grade (the
// employee's, or chosen and saved when blank), Sub Band of that grade, Gross Amount from the grade's
// sub band row, From Date. Creates the Salary Structure Assignment (Base = Gross Amount, the grade's
// Default Salary Structure), submitted unless "Submit" is unticked.
// Cost Centers table (ClickUp 14yr2e589er): the salary cost split across cost centers, total 100%,
// copied to the assignment's Cost Centers (payroll_cost_centers), which payroll splits the cost by.
// ClickUp 14yr2e5964a: the button first checks the payroll fields the assignment's submit needs
// (setup/employee_payroll_fields.py, Payroll Bank Details first). Any missing: no popup, a message
// listing them, and the form goes to the first one so HR can fill it at once.
function alt_create_salary_structure(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the employee first."));
		return;
	}
	frappe
		.xcall("alantech_erp.setup.employee_payroll_fields.get_missing_payroll_fieldnames", {
			employee: frm.doc.name,
		})
		.then((missing) => {
			if (missing && missing.length) alt_payroll_fields_missing(frm, missing);
			else alt_open_create_salary_structure(frm);
		});
}

function alt_payroll_fields_missing(frm, missing) {
	const esc = (rows) => rows.map((r) => `<li>${frappe.utils.escape_html(r.label)}</li>`).join("");
	const bank = missing.filter((r) => r.bank);
	const other = missing.filter((r) => !r.bank);
	let message = "";
	if (bank.length) message += `<p>${__("Please fill Payroll Bank Details fields:")}</p><ul>${esc(bank)}</ul>`;
	if (other.length) {
		message += `<p>${
			bank.length ? __("And these payroll fields:") : __("Please fill these payroll fields:")
		}</p><ul>${esc(other)}</ul>`;
	}
	const first = missing[0].fieldname;
	const go = () => frm.fields_dict[first] && frm.scroll_to_field(first);
	const dialog = frappe.msgprint({
		title: __("Fill Payroll Details First"),
		message,
		indicator: "orange",
	});
	go(); // the field's tab is open behind the message
	// and has the cursor once it closes (custom_onhide: frappe's own onhide clears the dialog)
	if (dialog) dialog.custom_onhide = () => setTimeout(go, 100);
}

function alt_open_create_salary_structure(frm) {
	const method = "alantech_erp.setup.salary_structure_popup.";
	let grade_details = { sub_bands: [] };

	const dialog = new frappe.ui.Dialog({
		title: __("Create Salary Structure"),
		fields: [
			{
				fieldname: "grade",
				fieldtype: "Link",
				options: "Employee Grade",
				label: __("Grade"),
				reqd: 1,
				default: frm.doc.grade,
				read_only: frm.doc.grade ? 1 : 0,
				description: frm.doc.grade ? "" : __("Saved to the employee."),
				onchange: () => load_grade(),
			},
			{
				fieldname: "sub_band",
				fieldtype: "Link",
				options: "Sub Band",
				label: __("Sub Band"),
				reqd: 1,
				get_query: () => ({
					filters: { name: ["in", grade_details.sub_bands.map((r) => r.sub_band)] },
				}),
				onchange: () => set_gross(),
			},
			// ClickUp 14yr2e5964a: filled from Grade + Sub Band, HR may change it (the Base)
			{
				fieldname: "gross_amount",
				fieldtype: "Currency",
				label: __("Gross Amount"),
				reqd: 1,
				non_negative: 1,
				description: __("From the Grade and Sub Band; change it if needed."),
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "from_date",
				fieldtype: "Date",
				label: __("From Date"),
				reqd: 1,
				default: frappe.datetime.get_today(),
				onchange: () => alt_show_income_tax_slab(dialog, frm.doc.company),
			},
			alt_employment_state_field(),
			alt_income_tax_slab_field(),
			{ fieldname: "salary_structure", fieldtype: "Data", label: __("Salary Structure"), read_only: 1 },
			{
				fieldname: "submit",
				fieldtype: "Check",
				label: __("Submit"),
				default: 1,
				description: __("Untick to keep the assignment as a draft."),
			},
			...alt_cost_center_fields(
				frm,
				frm.doc.payroll_cost_center ? [{ cost_center: frm.doc.payroll_cost_center, percentage: 100 }] : [],
				() => dialog
			),
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			const cost_centers = alt_cost_center_rows(dialog);
			if (!alt_cost_centers_ok(cost_centers)) return;
			dialog.disable_primary_action();
			frappe
				.xcall(method + "create_salary_structure_assignment", {
					cost_centers,
					employee: frm.doc.name,
					grade: values.grade,
					sub_band: values.sub_band,
					gross_amount: values.gross_amount,
					from_date: values.from_date,
					employment_state: values.employment_state,
					submit: values.submit ? 1 : 0,
				})
				.then((r) => {
					dialog.hide();
					frappe.show_alert({
						message: __("Salary Structure Assignment {0} {1}", [
							`<a href="/app/salary-structure-assignment/${encodeURIComponent(r.name)}">${frappe.utils.escape_html(r.name)}</a>`,
							r.docstatus === 1 ? __("submitted") : __("saved as draft"),
						]),
						indicator: "green",
					});
					frm.reload_doc(); // grade may be new; refresh also re-checks the button
				})
				.finally(() => dialog.enable_primary_action());
		},
	});

	function set_gross() {
		const sub_band = dialog.get_value("sub_band");
		const row = grade_details.sub_bands.find((r) => r.sub_band === sub_band);
		dialog.set_value("gross_amount", row ? row.gross_amount : null);
	}

	function load_grade() {
		const grade = dialog.get_value("grade");
		grade_details = { sub_bands: [] };
		dialog.set_value("sub_band", null);
		dialog.set_value("gross_amount", null);
		dialog.set_value("salary_structure", null);
		if (!grade) return;
		frappe.xcall(method + "get_grade_details", { grade }).then((details) => {
			if (dialog.get_value("grade") !== grade) return; // grade changed meanwhile
			grade_details = details;
			dialog.set_value("salary_structure", details.salary_structure || __("None: set it on the grade"));
			// ClickUp 14yr2e586vb: an empty Sub Band list says why (e.g. Grade1 has no Sub Bands rows)
			dialog.set_df_property(
				"sub_band",
				"description",
				details.sub_bands.length
					? ""
					: `<span class="text-danger">${__("Grade {0} has no sub bands. Add them on the grade first.", [frappe.utils.escape_html(grade)])}</span>`
			);
		});
	}

	dialog.show();
	load_grade();
	alt_watch_cost_centers(dialog);
	alt_load_employment_states(dialog);
	alt_show_income_tax_slab(dialog, frm.doc.company);
}

// Employment State of the Create / Edit Salary Structure popups (ClickUp 14yr2e58ft2): saved in
// India Payroll's Employment State of the assignment (Professional Tax). Indian states and union
// territories from the server; Kerala, or the current assignment's state when editing.
function alt_employment_state_field(current) {
	return {
		fieldname: "employment_state",
		fieldtype: "Select",
		label: __("Employment State"),
		options: [current || "Kerala"],
		default: current || "Kerala",
		reqd: 1,
		description: __("The state the employee works in (Professional Tax)."),
	};
}

// Income Tax Slab of the Create / Edit popups (ClickUp 14yr2e589ev): read-only, the slab the
// assignment gets on save for the From Date (setup/income_tax_slab.py, same rule).
function alt_income_tax_slab_field() {
	return {
		fieldname: "income_tax_slab",
		fieldtype: "Data",
		label: __("Income Tax Slab"),
		read_only: 1,
		description: __("In force on the From Date; filled on save."),
	};
}

function alt_show_income_tax_slab(dialog, company) {
	const from_date = dialog.get_value("from_date");
	if (!from_date) {
		dialog.set_value("income_tax_slab", "");
		return;
	}
	frappe
		.xcall("alantech_erp.setup.income_tax_slab.get_slab_for_popup", { from_date, company })
		.then((slab) => {
			if (dialog.get_value("from_date") !== from_date) return; // changed meanwhile
			dialog.set_value("income_tax_slab", slab || __("None in force on this date"));
		});
}

function alt_load_employment_states(dialog, current) {
	frappe
		.xcall("alantech_erp.setup.salary_structure_popup.get_employment_states")
		.then(({ states, default: fallback }) => {
			if (!states.length) {
				// India Payroll not installed: no Employment State to save
				dialog.set_df_property("employment_state", "reqd", 0);
				dialog.set_df_property("employment_state", "hidden", 1);
				return;
			}
			dialog.set_df_property("employment_state", "options", states);
			dialog.set_value("employment_state", states.includes(current) ? current : fallback);
		});
}

// Cost Centers table of the Create / Edit Salary Structure popups (ClickUp 14yr2e589er): Cost Center
// + Allocation % (whole numbers, like HRMS's Employee Cost Center), total shown under it and 100%
// required; the server checks again (salary_structure_popup.clean_cost_centers).
function alt_cost_center_fields(frm, rows, get_dialog) {
	return [
		{
			fieldtype: "Section Break",
			label: __("Cost Centers"),
			description: __("Use this table to allocate the employee's salary across multiple cost centers."),
		},
		{
			fieldname: "cost_centers",
			fieldtype: "Table",
			label: __("Cost Centers"),
			in_place_edit: true,
			data: rows.map((r) => ({ cost_center: r.cost_center, percentage: r.percentage })),
			get_data: () => get_dialog().fields_dict.cost_centers.df.data,
			fields: [
				{
					fieldname: "cost_center",
					fieldtype: "Link",
					options: "Cost Center",
					label: __("Cost Center"),
					in_list_view: 1,
					reqd: 1,
					get_query: () => ({ filters: { company: frm.doc.company, is_group: 0, disabled: 0 } }),
				},
				{
					fieldname: "percentage",
					fieldtype: "Int",
					label: __("Allocation %"),
					in_list_view: 1,
					reqd: 1,
					onchange: () => alt_show_cost_center_total(get_dialog()),
				},
			],
		},
		{ fieldname: "allocation_total", fieldtype: "HTML" },
	];
}

// rows with a cost center or a percentage
function alt_cost_center_rows(dialog) {
	return (dialog.fields_dict.cost_centers.df.data || [])
		.filter((r) => r.cost_center || r.percentage)
		.map((r) => ({ cost_center: r.cost_center || null, percentage: cint(r.percentage) }));
}

function alt_cost_centers_ok(rows) {
	const total = rows.reduce((sum, r) => sum + r.percentage, 0);
	if (rows.length && total !== 100) {
		frappe.msgprint(__("Total allocation across cost centers must be 100%. It is {0}%.", [total]));
		return false;
	}
	return true;
}

function alt_show_cost_center_total(dialog) {
	const total = alt_cost_center_rows(dialog).reduce((sum, r) => sum + r.percentage, 0);
	const ok = total === 100;
	dialog.fields_dict.allocation_total.$wrapper.html(
		`<div class="${ok ? "text-muted" : "text-danger"} small">${__("Total allocation: {0}%", [total])}${
			ok ? "" : " " + __("(must be 100%)")
		}</div>`
	);
}

function alt_watch_cost_centers(dialog) {
	alt_show_cost_center_total(dialog);
	// rows added / removed / edited in the grid: keep the total current
	dialog.fields_dict.cost_centers.grid.wrapper.on("change click", () =>
		setTimeout(() => alt_show_cost_center_total(dialog), 0)
	);
}

// View Salary Structure popup (ClickUp 14yr2e586v8, setup/salary_structure_view.py): the active
// assignment with its Earnings and Deductions (basis and monthly amount from HRMS's salary slip
// preview). Edit, for the HR Manager only (checked on the server too), makes a new assignment
// from a later From Date with the chosen Sub Band; the current one stays for the months before.
function alt_view_salary_structure(frm) {
	const method = "alantech_erp.setup.salary_structure_view.";
	frappe.xcall(method + "get_salary_structure_view", { employee: frm.doc.name }).then((view) => {
		const esc = frappe.utils.escape_html;
		const money = (value) =>
			value === null || value === undefined ? "-" : format_currency(value, view.currency);
		const table = (title, rows, total) => `
			<h5 class="mt-4 mb-2">${esc(title)}</h5>
			<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Component")}</th><th>${__("Formula / Percentage")}</th>
					<th class="text-right">${__("Amount")}</th></tr></thead>
				<tbody>${
					rows.length
						? rows
								.map(
									(r) => `<tr><td>${esc(r.component)}</td><td>${esc(r.basis)}</td>
									<td class="text-right">${money(r.amount)}</td></tr>`
								)
								.join("")
						: `<tr><td colspan="3" class="text-muted">${__("None")}</td></tr>`
				}</tbody>
				<tfoot><tr><th colspan="2">${__("Total")}</th><th class="text-right">${money(total)}</th></tr></tfoot>
			</table>`;
		const link = `<a href="/app/salary-structure-assignment/${encodeURIComponent(view.assignment)}">${esc(view.assignment)}</a>`;
		const summary = [
			[__("Salary Structure"), esc(view.salary_structure)],
			[__("Assignment"), link],
			[__("From Date"), esc(frappe.datetime.str_to_user(view.from_date))],
			[__("Grade"), esc(view.grade || "-")],
			[__("Sub Band"), esc(view.sub_band || "-")],
			[__("Base (Gross)"), money(view.base)],
			[__("Income Tax Slab"), esc(view.income_tax_slab || "-")],
			[__("Employment State"), esc(view.employment_state || "-")],
			[
				__("Cost Centers"),
				(view.cost_centers || []).map((r) => `${esc(r.cost_center)} (${cint(r.percentage)}%)`).join("<br>") || "-",
			],
		]
			.map(([label, value]) => `<div class="col-sm-4 mb-2"><div class="text-muted small">${label}</div><div>${value}</div></div>`)
			.join("");

		const dialog = new frappe.ui.Dialog({
			title: __("Salary Structure"),
			size: "large",
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});
		dialog.fields_dict.body.$wrapper.html(`
			<div class="row">${summary}</div>
			${view.amount_error ? `<div class="alert alert-warning">${__("Amounts could not be worked out")}: ${esc(view.amount_error)}</div>` : ""}
			${table(__("Earnings"), view.earnings, view.total_earnings)}
			${table(__("Deductions"), view.deductions, view.total_deductions)}
			<div class="text-right font-weight-bold">${__("Net Pay")}: ${money(view.net)}</div>
			<div class="text-muted small mt-2">${__("Monthly amounts for a full month, before deductions for unpaid days.")}</div>`);
		if (view.can_edit) {
			dialog.set_primary_action(__("Edit"), () => {
				dialog.hide();
				alt_edit_salary_structure(frm, view);
			});
		}
		dialog.show();
	});
}

function alt_edit_salary_structure(frm, view) {
	const method = "alantech_erp.setup.salary_structure_";
	let sub_bands = [];
	let ready = false;
	const today = frappe.datetime.get_today();
	const dialog = new frappe.ui.Dialog({
		title: __("Edit Salary Structure"),
		fields: [
			// how to edit (ClickUp 14yr2e586vb sign-off point): a new assignment keeps the salary
			// history; correcting cancels and amends the current one, refused on the server once a
			// submitted salary slip uses it
			{
				fieldname: "edit_mode",
				fieldtype: "Select",
				label: __("How"),
				options: [
					{ value: "new", label: __("New assignment from a new From Date") },
					{ value: "amend", label: __("Correct the current assignment (cancel and amend)") },
				],
				default: "new",
				reqd: 1,
				onchange: () => ready && set_mode(), // not while the dialog is being built
			},
			{ fieldname: "mode_note", fieldtype: "HTML" },
			{ fieldname: "grade", fieldtype: "Link", options: "Employee Grade", label: __("Grade"), default: frm.doc.grade, read_only: 1 },
			{
				fieldname: "sub_band",
				fieldtype: "Link",
				options: "Sub Band",
				label: __("Sub Band"),
				reqd: 1,
				default: view.sub_band,
				get_query: () => ({ filters: { name: ["in", sub_bands.map((r) => r.sub_band)] } }),
				onchange: () => set_gross(),
			},
			// ClickUp 14yr2e5964a: editable; the current Base while the Sub Band stays, else the
			// new sub band's gross from the grade
			{
				fieldname: "gross_amount",
				fieldtype: "Currency",
				label: __("Gross Amount"),
				reqd: 1,
				non_negative: 1,
				default: view.base,
				description: __("From the Grade and Sub Band; change it if needed."),
			},
			{
				fieldname: "from_date",
				fieldtype: "Date",
				label: __("From Date"),
				reqd: 1,
				default: today > view.from_date ? today : null,
				description: __("After {0}.", [frappe.datetime.str_to_user(view.from_date)]),
				depends_on: "eval:doc.edit_mode==='new'",
				mandatory_depends_on: "eval:doc.edit_mode==='new'",
				onchange: () => alt_show_income_tax_slab(dialog, frm.doc.company),
			},
			// the current assignment's state; changed when the employee moves to another state
			alt_employment_state_field(view.employment_state),
			alt_income_tax_slab_field(),
			{ fieldname: "submit", fieldtype: "Check", label: __("Submit"), default: 1, description: __("Untick to keep the new assignment as a draft.") },
			// the current assignment's split, else the employee's Payroll Cost Center
			...alt_cost_center_fields(
				frm,
				view.cost_centers && view.cost_centers.length
					? view.cost_centers
					: frm.doc.payroll_cost_center
					? [{ cost_center: frm.doc.payroll_cost_center, percentage: 100 }]
					: [],
				() => dialog
			),
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			const cost_centers = alt_cost_center_rows(dialog);
			if (!alt_cost_centers_ok(cost_centers)) return;
			dialog.disable_primary_action();
			frappe
				.xcall(method + "view.revise_salary_structure", {
					cost_centers,
					employee: frm.doc.name,
					sub_band: values.sub_band,
					gross_amount: values.gross_amount,
					from_date: values.edit_mode === "amend" ? null : values.from_date,
					employment_state: values.employment_state,
					submit: values.submit ? 1 : 0,
					mode: values.edit_mode,
				})
				.then((r) => {
					dialog.hide();
					const link = `<a href="/app/salary-structure-assignment/${encodeURIComponent(r.name)}">${frappe.utils.escape_html(r.name)}</a>`;
					const status = r.docstatus === 1 ? __("submitted") : __("saved as draft");
					frappe.show_alert({
						message: r.amended_from
							? __("Salary Structure Assignment {0} {1}; {2} cancelled", [link, status, frappe.utils.escape_html(r.amended_from)])
							: __("Salary Structure Assignment {0} {1}", [link, status]),
						indicator: "green",
					});
					frm.reload_doc();
				})
				.finally(() => dialog.enable_primary_action());
		},
	});
	function set_gross() {
		if (!ready) return;
		const sub_band = dialog.get_value("sub_band");
		if (sub_band === view.sub_band && view.base) return dialog.set_value("gross_amount", view.base);
		const row = sub_bands.find((r) => r.sub_band === sub_band);
		dialog.set_value("gross_amount", row ? row.gross_amount : null);
	}

	// the note and the From Date follow the chosen way; correcting keeps the current From Date
	function set_mode() {
		const amend = dialog.get_value("edit_mode") === "amend";
		const current = frappe.utils.escape_html(view.assignment);
		const since = frappe.datetime.str_to_user(view.from_date);
		dialog.fields_dict.mode_note.$wrapper.html(
			`<p class="text-muted">${
				amend
					? __(
							"The current assignment ({0}, from {1}) is cancelled and replaced by a corrected copy from the same date. Only possible while no submitted salary slip uses it.",
							[current, since]
					  )
					: __("A new assignment starts on the From Date below. The current one ({0}, from {1}) stays for the months before.", [
							current,
							since,
					  ])
			}</p>`
		);
		dialog.set_value("from_date", amend ? view.from_date : today > view.from_date ? today : null);
		alt_show_income_tax_slab(dialog, frm.doc.company);
	}

	dialog.show();
	ready = true;
	set_mode();
	alt_watch_cost_centers(dialog);
	alt_load_employment_states(dialog, view.employment_state);
	if (frm.doc.grade) {
		frappe.xcall(method + "popup.get_grade_details", { grade: frm.doc.grade }).then((details) => {
			sub_bands = details.sub_bands;
			set_gross();
		});
	}
}

// Bank / statutory numbers (UAN, ESIC IP, IFSC, MICR, PF, Bank A/C, IBAN, names): checked as soon
// as a value is entered, shown in red under the field; the save is refused by
// employee_bank_details.validate_bank_details with the same messages.
const ALT_BANK_FIELDS = [
	"uan_number", "pf_name", "esic_card_no", "ifsc_code", "alt_ifsc_code", "micr_code",
	"provident_fund_account", "bank_ac_no", "alt_bank_account_holder", "bank_name",
	"alt_bank_branch", "iban",
];

function alt_check_bank_field(frm, fieldname) {
	const field = frm.fields_dict[fieldname];
	if (!field) return;
	if (field.alt_description === undefined) field.alt_description = field.df.description || "";
	const value = frm.doc[fieldname] || "";
	const show = (error) => {
		field.df.invalid = !!error;
		field.set_invalid();
		field.set_description(
			error ? `<span class="text-danger">${__(field.df.label)} ${error}</span>` : field.alt_description
		);
	};
	if (!value) return show(null);
	frappe
		.xcall("alantech_erp.setup.employee_bank_details.check_bank_field", { fieldname, value })
		.then((r) => {
			if ((frm.doc[fieldname] || "") !== value) return; // changed again meanwhile
			if (r.value && r.value !== value) frm.set_value(fieldname, r.value); // upper-cased / spaces removed
			show(r.error);
		});
}

frappe.ui.form.on(
	"Employee",
	Object.fromEntries(ALT_BANK_FIELDS.map((f) => [f, (frm) => alt_check_bank_field(frm, f)]))
);

// Employment dates (setup/employee_dates.py checks the same on save): Offer Date on or before Date of
// Joining; Confirmation Date after it; with a Probation Period (Months), Confirmation Date = Date of
// Joining + those months, filled and kept in step (read-only then).
frappe.ui.form.on("Employee", {
	refresh(frm) {
		alt_employment_dates.apply(frm);
	},
	date_of_joining(frm) {
		alt_employment_dates.apply(frm, true);
		alt_employment_dates.check(frm, "date_of_joining");
	},
	alt_probation_period(frm) {
		alt_employment_dates.apply(frm, true);
	},
	scheduled_confirmation_date(frm) {
		alt_employment_dates.check(frm, "scheduled_confirmation_date");
	},
	final_confirmation_date(frm) {
		alt_employment_dates.check(frm, "final_confirmation_date");
	},
});

const alt_employment_dates = {
	expected(frm) {
		const months = cint(frm.doc.alt_probation_period);
		return frm.doc.date_of_joining && months > 0
			? moment(frm.doc.date_of_joining).add(months, "months").format("YYYY-MM-DD") // same as Python add_months
			: null;
	},

	// date pickers limited by the Date of Joining; Confirmation Date from the probation
	apply(frm, fill) {
		const joining = frm.doc.date_of_joining;
		const picker = (fieldname, options) => {
			const field = frm.fields_dict[fieldname];
			if (field && field.datepicker) field.datepicker.update(options);
		};
		picker("scheduled_confirmation_date", { maxDate: joining ? frappe.datetime.str_to_obj(joining) : null });
		picker("final_confirmation_date", {
			minDate: joining ? moment(joining).add(1, "days").toDate() : null,
		});
		const expected = alt_employment_dates.expected(frm);
		frm.set_df_property("final_confirmation_date", "read_only", expected ? 1 : 0);
		frm.set_df_property(
			"final_confirmation_date",
			"description",
			expected
				? __("Date of Joining + Probation Period ({0} month(s)). Clear the Probation Period to enter another date.", [cint(frm.doc.alt_probation_period)])
				: ""
		);
		if (fill && expected && frm.doc.final_confirmation_date !== expected) {
			frm.set_value("final_confirmation_date", expected);
		}
	},

	// a date that breaks the order: message at once, value cleared (the server refuses it anyway)
	check(frm, changed) {
		const { date_of_joining: joining, scheduled_confirmation_date: offer, final_confirmation_date: confirmation } = frm.doc;
		if (!joining) return;
		const user = (d) => frappe.datetime.str_to_user(d);
		if (offer && frappe.datetime.get_day_diff(offer, joining) > 0) {
			frappe.msgprint({
				title: __("Check the Employment Dates"),
				indicator: "orange",
				message: __("Offer Date ({0}) cannot be after the Date of Joining ({1}).", [user(offer), user(joining)]),
			});
			if (changed === "scheduled_confirmation_date") frm.set_value("scheduled_confirmation_date", null);
		}
		if (confirmation && frappe.datetime.get_day_diff(confirmation, joining) <= 0) {
			frappe.msgprint({
				title: __("Check the Employment Dates"),
				indicator: "orange",
				message: __("Confirmation Date ({0}) must be after the Date of Joining ({1}).", [user(confirmation), user(joining)]),
			});
			if (changed === "final_confirmation_date") frm.set_value("final_confirmation_date", null);
		}
	},
};


// Uniform deduction on resignation (ClickUp 14yr2e58xa2): HR sees the employee's Uniform Deduction
// here, so the confirmation can be reopened from the employee's record.
function alt_uniform_deduction(frm) {
	if (frm.is_new() || !frappe.model.can_read("Uniform Deduction")) return;
	frappe
		.xcall("alantech_erp.alantech.doctype.uniform_deduction.uniform_deduction.get_for_employee", {
			employee: frm.doc.name,
		})
		.then((d) => {
			if (!d || frm.doc.name !== cur_frm?.doc?.name) return;
			const open = () => frappe.set_route("Form", "Uniform Deduction", d.name);
			frm.add_custom_button(__("Uniform Deduction"), open, __("View"));
			if (d.status === "Pending Confirmation") {
				frm.dashboard.set_headline_alert(
					`${__("Uniform deduction of {0} is waiting for HR confirmation.", [
						format_currency(d.deduction_amount, d.currency),
					])} <a class="alt-open-uniform-deduction">${__("Confirm or Skip")}</a>`,
					"orange"
				);
				frm.dashboard.wrapper.find(".alt-open-uniform-deduction").on("click", open);
			}
		});
}

// Profile tab (HRMS employee_profile island): it loads the profile only when the employee changes,
// so after a Save (or a reload of the record) it kept showing the old values until the page was
// reloaded. Mounted again whenever the saved record changes (its "modified" time).
frappe.ui.form.on("Employee", {
	refresh(frm) {
		const control = frm.fields_dict.employee_profile;
		if (!control || frm.is_new()) return;
		const stamp = `${frm.doc.name}|${frm.doc.modified}`;
		const previous = control.__alt_profile_stamp;
		control.__alt_profile_stamp = stamp;
		// first load, or another employee: the island loads it itself
		if (!previous || previous.split("|")[0] !== frm.doc.name || previous === stamp) return;
		if (!control.island) return;
		control.unmount();
		control.refresh_input();
	},
});

// Bulk Actions: one dropdown on the Employee form in place of the "Create Assignments" group
// (HRMS), the "Create Salary Structure" / "View Salary Structure" button and the "Assets" group.
// The code that adds those buttons is unchanged (same permissions, status checks and actions):
// their toolbar entries are only hidden, and the menu is built from them every time it opens, so
// buttons added later (the HRMS masters check, the salary check) show without a refresh.
// Create Assignment and Assets are submenus; the salary button is a plain row.
const alt_bulk_actions = {
	LABEL: __("Bulk Actions"),
	ASSIGNMENTS: __("Create Assignments"),
	ASSETS: __("Assets"),

	setup(frm) {
		const page = frm.page;
		if (!page || !page.inner_toolbar || page.__alt_bulk_observer) return;
		// buttons come and go on every refresh and after server checks: follow the toolbar
		page.__alt_bulk_observer = new MutationObserver(() => alt_bulk_actions.sync(frm));
		page.__alt_bulk_observer.observe(page.inner_toolbar[0], { childList: true, subtree: true });
		alt_bulk_actions.sync(frm);
	},

	group(page, label) {
		return page.inner_toolbar.find(`.inner-group-button[data-label="${encodeURIComponent(label)}"]`);
	},

	salary_buttons(page) {
		return ALT_SALARY_BUTTONS.map((label) =>
			page.inner_toolbar.find(`button[data-label="${encodeURIComponent(label)}"]`)
		).filter(($btn) => $btn.length);
	},

	// rows of a hidden group, as its own dropdown would show them (clicking runs its handlers)
	submenu(page, $group) {
		if (!$group.length) return [];
		return page.build_inner_group_options($group.children(".dropdown-menu"));
	},

	options(frm) {
		const page = frm.page;
		const items = [];
		const assignments = this.submenu(page, this.group(page, this.ASSIGNMENTS));
		if (assignments.length) items.push({ label: __("Create Assignment"), submenu: assignments });
		this.salary_buttons(page).forEach(($btn) =>
			items.push({
				label: decodeURIComponent($btn.attr("data-label")),
				onclick: () => $btn.trigger("click"),
			})
		);
		const assets = this.submenu(page, this.group(page, this.ASSETS));
		if (assets.length) items.push({ label: this.ASSETS, submenu: assets });
		return items;
	},

	sync(frm) {
		const page = frm.page;
		const sources = [
			this.group(page, this.ASSIGNMENTS),
			this.group(page, this.ASSETS),
			...this.salary_buttons(page),
		].filter(($el) => $el.length);
		sources.forEach(($el) => $el.addClass("alt-bulk-source").css("display", "none"));

		let $bulk = page.inner_toolbar.children(".alt-bulk-actions");
		if (!sources.length) {
			$bulk.addClass("hide");
			return;
		}
		if (!$bulk.length) {
			// same markup as Frappe's group buttons, so clear_inner_toolbar tears it down too
			$bulk = $(
				`<div class="inner-group-button alt-bulk-actions" data-label="${encodeURIComponent(this.LABEL)}"></div>`
			);
			const $btn = frappe.ui
				.button({ label: this.LABEL, icon_right: "chevrons-up-down", css_class: "ellipsis" })
				.appendTo($bulk);
			$bulk.data(
				"es_dropdown",
				new frappe.ui.Dropdown({ trigger: $btn, options: () => alt_bulk_actions.options(frm) })
			);
			// where the first of the replaced buttons was
			$bulk.insertBefore(page.inner_toolbar.children(".alt-bulk-source").first());
		}
		$bulk.removeClass("hide");
	},
};

frappe.ui.form.on("Employee", {
	refresh(frm) {
		alt_bulk_actions.setup(frm);
	},
});
