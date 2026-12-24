// Employee Self Service portal (/desk/employee-self-service/...), Appraisal:
//   - no "Add Appraisal": appraisals are created by HR (frappe.model.can_create is false there);
//   - the appraisal cannot be edited in the portal: no Edit in the row menu, the form read-only;
//   - an appraisal in "Self Appraisal": "Submit Self Appraisal" in the row menu (and on the form)
//     opens a dialog with the self ratings (KPIs, Competence Objectives 1-5, criteria stars) and
//     reflections; Submit saves them and moves the appraisal to Manager Review in one step.
//     Save Draft keeps them for later.
// The Appraisal form in HR & Payroll: the employee's own appraisal has the same button and dialog. A star in
// the form's table only opens the row's read-only details, so the ratings are not given there.
// Server: alantech_erp.employee_self_service.api.get_self_appraisal / submit_self_appraisal.
(function () {
	const DOCTYPE = "Appraisal";
	const SELF = "Self Appraisal";
	const SUBMIT = "Submit Self Appraisal"; // workflow action
	const NO_CREATE = [DOCTYPE];
	const API = "alantech_erp.employee_self_service.api.";

	function inPortal() {
		return window.location.pathname.startsWith("/desk/employee-self-service/");
	}

	// no Add button in the portal (alantech_branding's toolbar and Frappe's own both ask this)
	function patchCanCreate() {
		if (!frappe.model || !frappe.model.can_create) return setTimeout(patchCanCreate, 50);
		const original = frappe.model.can_create;
		if (original.__altEss) return;
		const patched = function (doctype) {
			if (inPortal() && NO_CREATE.includes(doctype)) return false;
			return original.apply(this, arguments);
		};
		patched.__altEss = true;
		frappe.model.can_create = patched;
	}
	patchCanCreate();

	window.alt_list_row_hooks = window.alt_list_row_hooks || {};
	window.alt_list_row_hooks[DOCTYPE] = (items, { lv, name, row }) => {
		if (!inPortal()) return items;
		const out = items.filter((i) => i.label !== __("Edit"));
		if (row.workflow_state === SELF) {
			out.push({ label: __("Submit Self Appraisal"), action: () => openSelfAppraisal(name, () => lv.refresh()) });
		}
		return out;
	};

	frappe.ui.form.on(DOCTYPE, {
		refresh(frm) {
			if (!inPortal()) {
				restoreForm(frm);
				return ownFormButton(frm);
			}
			if (frm.is_new()) return;
			frm.disable_form();
			frm.disable_save();
			showEmptyFields(frm);
			// the workflow's own buttons would submit without the dialog: replaced by ours
			setTimeout(() => {
				frm.page.clear_actions_menu && frm.page.clear_actions_menu();
				frm.page.clear_primary_action && frm.page.clear_primary_action();
				if (frm.doc.workflow_state === SELF && frm.doc.employee === frappe.boot.alantech_employee) {
					frm.page.set_primary_action(__("Submit Self Appraisal"), () =>
						openSelfAppraisal(frm.doc.name, () => frm.reload_doc())
					);
				}
			}, 0);
		},

		// Actions > Submit Self Appraisal on the form: the dialog, not a submit with empty ratings
		before_workflow_action(frm) {
			if (frm.selected_workflow_action !== SUBMIT || !isOwn(frm)) return;
			frappe.dom.unfreeze();
			rateOnForm(frm);
			return Promise.reject();
		},
	});

	function isOwn(frm) {
		return (
			!frm.is_new() &&
			frm.doc.docstatus === 0 &&
			(frm.doc.workflow_state || SELF) === SELF &&
			!!frappe.boot.alantech_employee &&
			frm.doc.employee === frappe.boot.alantech_employee
		);
	}

	function rateOnForm(frm) {
		const open = () => openSelfAppraisal(frm.doc.name, () => frm.reload_doc());
		return frm.is_dirty() ? frm.save().then(open) : open();
	}

	function ownFormButton(frm) {
		if (!isOwn(frm)) return;
		frm.add_custom_button(__(SUBMIT), () => rateOnForm(frm)).addClass("btn-primary");
		frm.set_intro("");
		frm.set_intro(__("Use {0} to give your ratings and reflections.", [__(SUBMIT).bold()]), "blue");
	}

	// disable_form makes every field read-only, and Frappe hides empty read-only fields: the Self
	// Appraisal tab (ratings, reflections, still empty before the self appraisal) came up blank.
	// The fields HR can fill are shown read-only even when empty, so the tabs match HR & Payroll's.
	function showEmptyFields(frm) {
		const editable = new Set(
			(frm.meta.fields || []).filter((df) => !df.read_only && !df.hidden).map((df) => df.fieldname)
		);
		(frm.fields || []).forEach((control) => {
			const df = control.df;
			if (!df || !editable.has(df.fieldname) || df.__altEssShown) return;
			df.__altEssShown = true;
			df.get_status = () =>
				df.hidden ||
				frappe.perm.get_field_display_status(df, frm.doc, frm.perm) === "None"
					? "None"
					: "Read";
		});
		frm.refresh_fields();
	}

	// Frappe keeps a document's field settings between routes: the same appraisal opened next
	// from HR & Payroll gets its fields back as the doctype defines them
	function restoreForm(frm) {
		const meta = {};
		(frm.meta.fields || []).forEach((df) => (meta[df.fieldname] = df));
		let changed = false;
		(frm.fields || []).forEach((control) => {
			const df = control.df;
			if (!df || !df.__altEssShown) return;
			delete df.get_status;
			delete df.__altEssShown;
			df.read_only = meta[df.fieldname] ? meta[df.fieldname].read_only : df.read_only;
			changed = true;
		});
		if (changed) {
			frm.perm = frappe.perm.get_perm(frm.doctype, frm.doc);
			frm.refresh_fields();
		}
	}

	function ratingOptions() {
		return ["", "1", "2", "3", "4", "5"].join("\n");
	}

	function openSelfAppraisal(name, done) {
		frappe.xcall(API + "get_self_appraisal", { appraisal: name }).then((data) => {
			const fields = [];
			const keys = { alt_kpis: [], alt_competences: [], self_ratings: [] };
			const esc = frappe.utils.escape_html;
			const group = (label, rows, table, fieldtype) => {
				if (!rows.length) return;
				fields.push({ fieldtype: "Section Break", label: __(label) });
				rows.forEach((r, i) => {
					const fieldname = `${table}_${i}`;
					keys[table].push([fieldname, r.row]);
					const bits = [r.weight ? __("Weight {0}%", [flt(r.weight)]) : "", r.target ? __("Target: {0}", [r.target]) : ""];
					fields.push({
						fieldname,
						fieldtype,
						label: r.label,
						options: fieldtype === "Select" ? ratingOptions() : undefined,
						default: fieldtype === "Select" ? (r.rating ? String(r.rating) : "") : r.rating || 0,
						description: esc(bits.filter(Boolean).join(" · ") || r.description || ""),
					});
				});
			};
			group("KPIs (rate 1 to 5)", data.kpis, "alt_kpis", "Select");
			group("Competence Objectives (rate 1 to 5)", data.competences, "alt_competences", "Select");
			group("Criteria", data.criteria, "self_ratings", "Rating");
			// nothing to rate: the appraisal has no template criteria / KPIs saved yet (HR sets them)
			if (!data.kpis.length && !data.competences.length && !data.criteria.length) {
				fields.push({
					fieldtype: "HTML",
					fieldname: "no_ratings",
					options: `<div class="alert alert-warning" style="margin:0">${__(
						"No rating criteria, KPIs or competences on this appraisal yet. Ask HR to set the Appraisal Template, or submit your reflections only."
					)}</div>`,
				});
			}
			fields.push({ fieldtype: "Section Break", label: __("Reflections") });
			fields.push({ fieldname: "reflections", fieldtype: "Text Editor", default: data.reflections || "" });

			// { table: { row: rating } } and how many are still empty
			const collect = (values) => {
				const ratings = { alt_kpis: {}, alt_competences: {}, self_ratings: {} };
				let missing = 0;
				Object.entries(keys).forEach(([table, pairs]) =>
					pairs.forEach(([fieldname, row]) => {
						const value = table === "self_ratings" ? flt(values[fieldname]) : cint(values[fieldname]);
						if (!value) missing += 1;
						ratings[table][row] = value;
					})
				);
				return { ratings, missing };
			};
			const send = (values, ratings, draft) =>
				frappe
					.xcall(API + "submit_self_appraisal", {
						appraisal: name,
						ratings,
						reflections: values.reflections || "",
						draft: draft ? 1 : 0,
					})
					.then((state) => {
						dialog.hide();
						frappe.show_alert({
							message: draft
								? __("Draft saved. Submit it when all ratings are given.")
								: __("Self appraisal submitted: now in {0}", [__(state)]),
							indicator: "green",
						});
						done && done();
					});

			const dialog = new frappe.ui.Dialog({
				title: __("Submit Self Appraisal") + (data.cycle ? ` · ${data.cycle}` : ""),
				size: "large",
				fields,
				primary_action_label: __("Submit Self Appraisal"),
				primary_action(values) {
					const { ratings, missing } = collect(values);
					if (missing) {
						frappe.msgprint({
							title: __("Self Ratings Missing"),
							message: __("Give every self rating before submitting ({0} missing).", [missing]),
							indicator: "orange",
						});
						return;
					}
					send(values, ratings, false);
				},
				secondary_action_label: __("Save Draft"),
				secondary_action() {
					const values = dialog.get_values(true) || {};
					send(values, collect(values).ratings, true);
				},
			});
			dialog.show();
		});
	}
})();
