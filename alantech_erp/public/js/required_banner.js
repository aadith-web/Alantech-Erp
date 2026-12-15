// "Required: ..." banner on every form: the mandatory fields still empty on a saved draft, in the
// orange block at the top of the form (new and saved drafts), the same as the Employee form's (employee.js, which keeps its
// own list and is skipped here). It follows the rule Frappe applies on save
// (frappe.ui.form.check_mandatory): reqd, or mandatory_depends_on true, and no value. Fields the
// user cannot fill on the form (hidden, read-only) are left to Frappe's save check. A required
// table is listed while it has no row or a row lacks one of its required values. Forms drawn by
// alantech_branding's global design (class "at-gtd") show that app's banner instead. Updated on refresh and as fields change. Its own block: a form's frm.set_intro stays.
(() => {
	if (window.__alt_required_banner) return;
	window.__alt_required_banner = true;

	const SKIP = ["Employee"]; // own banner (employee.js)
	const watched = new Set();

	function is_mandatory(frm, df) {
		if (df.alt_banner_reqd) return true; // see table_missing
		const expression = df.mandatory_depends_on;
		if (!expression) return !!df.reqd;
		try {
			if (typeof expression === "boolean") return expression;
			if (typeof expression === "function") return !!expression(frm.doc);
			if (expression.startsWith("eval:")) {
				return !!frappe.utils.eval(expression.slice(5), { doc: frm.doc, parent: frm.doc });
			}
			const value = frm.doc[expression];
			return Array.isArray(value) ? !!value.length : !!value;
		} catch (e) {
			return false; // a broken expression: Frappe's save check reports it
		}
	}

	const is_table = (df) => frappe.model.table_fields.includes(df.fieldtype);

	// a required table: missing with no row, or a row lacking one of its own required values (Frappe:
	// "In Sub Bands, ... is required in every row"). A table flagged alt_banner_reqd (asked for by the
	// server only, e.g. Employee Asset Handover's Assets, whose empty rows are dropped on save):
	// missing until one row is complete.
	function table_missing(frm, df) {
		const rows = frm.doc[df.fieldname] || [];
		const complete = (row) =>
			!frappe.meta
				.get_docfields(df.options, row.name)
				.some(
					(child) =>
						child.reqd &&
						!child.hidden &&
						!frappe.model.no_value_type.includes(child.fieldtype) &&
						!frappe.model.has_value(df.options, row.name, child.fieldname)
				);
		if (df.alt_banner_reqd && !df.reqd) return !rows.some(complete);
		return !rows.length || !rows.every(complete);
	}

	function missing_fields(frm) {
		const missing = [];
		// the Name box of a new record the user names: on the layout only, not in the DocType's fields
		const name_box = frm.fields_dict.__newname;
		if (frm.is_new() && name_box?.df.reqd && name_box.get_status() === "Write" && !(frm.doc.__newname || "").trim()) {
			missing.push(__(name_box.df.label));
		}
		for (const field of frm.meta.fields || []) {
			if (frappe.model.no_value_type.includes(field.fieldtype) && field.fieldtype !== "Table" && field.fieldtype !== "Table MultiSelect") continue;
			// the copy frm.toggle_reqd / set_df_property change, as check_mandatory reads it
			const df = frappe.meta.get_docfield(frm.doctype, field.fieldname, frm.docname) || field;
			if (!is_mandatory(frm, df)) continue;
			if (is_table(df) ? !table_missing(frm, df) : frappe.model.has_value(frm.doctype, frm.docname, df.fieldname)) continue;
			const control = frm.fields_dict[df.fieldname];
			if (!control || df.hidden || df.read_only || control.disp_status === "None") continue;
			missing.push(__(df.label || frappe.unscrub(df.fieldname), null, frm.doctype));
		}
		return missing;
	}

	function show(frm) {
		if (!frm || !frm.layout || !frm.doc) return;
		if (frm.__alt_required_msg) {
			frm.__alt_required_msg.remove();
			frm.__alt_required_msg = null;
		}
		if (
			SKIP.includes(frm.doctype) ||
			frm.meta.istable ||
			$(frm.page?.wrapper).hasClass("at-gtd") ||
			frm.doc.docstatus !== 0 ||
			!frm.perm?.[0]?.write
		) {
			return;
		}
		const missing = missing_fields(frm);
		if (!missing.length) return;
		const list = missing.map((label) => frappe.utils.escape_html(label)).join(", ");
		frm.__alt_required_msg = frm.layout.show_message(`<div>${__("Required: {0}", [list])}</div>`, "orange");
	}

	// typing in one field fires many changes: one update when it settles
	const update = frappe.utils.debounce(() => {
		const frm = window.cur_frm;
		if (frm && !SKIP.includes(frm.doctype)) show(frm);
	}, 300);

	function watch(doctype) {
		if (watched.has(doctype)) return;
		watched.add(doctype);
		frappe.model.on(doctype, "*", (fieldname, value, doc) => {
			const frm = window.cur_frm;
			if (!frm) return;
			// a field of the form, or of one of its table rows
			if ((frm.doctype === doc.doctype && frm.docname === doc.name) || (doc.parent === frm.docname && doc.parenttype === frm.doctype)) update();
		});
	}

	// rows added or removed: the table field itself does not change
	$(document).on("grid-row-render", () => update());

	// form-refresh fires before the fields and the doctype's refresh scripts (which may toggle_reqd):
	// the banner is drawn once those have run
	$(document).on("form-refresh", (e, frm) => {
		if (!frm || SKIP.includes(frm.doctype)) return;
		watch(frm.doctype);
		(frm.meta.fields || []).filter(is_table).forEach((df) => df.options && watch(df.options));
		update();
	});
})();
