// Employee Self Service portal (/desk/employee-self-service/...), Appraisal:
//   - no "Add Appraisal": appraisals are created by HR (frappe.model.can_create is false there);
//   - the appraisal cannot be edited in the portal: no Edit in the row menu, the form read-only;
//   - an appraisal in "Self Appraisal": "Submit Self Appraisal" in the row menu (and on the form)
//     opens a dialog with the self ratings (KPIs, Competence Objectives 1-5, criteria stars) and
//     reflections; Submit saves them and moves the appraisal to Manager Review in one step.
// Server: alantech_erp.employee_self_service.api.get_self_appraisal / submit_self_appraisal.
(function () {
	const DOCTYPE = "Appraisal";
	const SELF = "Self Appraisal";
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
			if (!inPortal() || frm.is_new()) return;
			frm.disable_form();
			frm.disable_save();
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
	});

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
			fields.push({ fieldtype: "Section Break", label: __("Reflections") });
			fields.push({ fieldname: "reflections", fieldtype: "Text Editor", default: data.reflections || "" });

			const dialog = new frappe.ui.Dialog({
				title: __("Submit Self Appraisal") + (data.cycle ? ` · ${data.cycle}` : ""),
				size: "large",
				fields,
				primary_action_label: __("Submit Self Appraisal"),
				primary_action(values) {
					const ratings = { alt_kpis: {}, alt_competences: {}, self_ratings: {} };
					let missing = 0;
					Object.entries(keys).forEach(([table, pairs]) =>
						pairs.forEach(([fieldname, row]) => {
							const value = table === "self_ratings" ? flt(values[fieldname]) : cint(values[fieldname]);
							if (!value) missing += 1;
							ratings[table][row] = value;
						})
					);
					if (missing) {
						frappe.msgprint({
							title: __("Self Ratings Missing"),
							message: __("Give every self rating before submitting ({0} missing).", [missing]),
							indicator: "orange",
						});
						return;
					}
					frappe
						.xcall(API + "submit_self_appraisal", {
							appraisal: name,
							ratings,
							reflections: values.reflections || "",
						})
						.then((state) => {
							dialog.hide();
							frappe.show_alert({ message: __("Self appraisal submitted: now in {0}", [__(state)]), indicator: "green" });
							done && done();
						});
				},
			});
			dialog.show();
		});
	}
})();
