// Payment Terms Template with "Percentage Entered by User" (setup/payment_milestones.py): its milestones come with
// 0% and the user types the percentages in the Payment Schedule. Here: the amount of a row as soon as its
// percentage is typed, what is still missing to 100% above the table, and the typed percentages kept when the
// document's date changes (ERPNext loads the template again then).
(() => {
	const TEMPLATE = "Payment Terms Template";
	const DONE = "Total 100%. Milestones at 0% are removed on saving.";
	const known = {};
	const by_user = (template) => {
		if (!template) return Promise.resolve(false);
		return (known[template] ??= frappe.db
			.get_value(TEMPLATE, template, "alt_user_percentage")
			.then(({ message }) => !!cint(message?.alt_user_percentage), () => false));
	};
	const date_of = (frm) => frm.doc.transaction_date || frm.doc.posting_date;
	const remember = (frm) => {
		frm.__alt_milestones = { doc: frm.docname, template: frm.doc.payment_terms_template, date: date_of(frm) };
	};

	function show_total(frm) {
		const field = frm.fields_dict.payment_terms_template;
		if (!field) return;
		const template = frm.doc.payment_terms_template;
		by_user(template).then((yes) => {
			if (template !== frm.doc.payment_terms_template) return;
			let text = "";
			if (yes && !frm.doc.docstatus) {
				const total = flt((frm.doc.payment_schedule || []).reduce((sum, row) => sum + flt(row.invoice_portion), 0), 2);
				const unused = (frm.doc.payment_schedule || []).some((row) => !flt(row.invoice_portion));
				if (total === 100) text = unused ? __(DONE) : "";
				else if (total < 100) text = __("Enter the percentage of each milestone below. Total {0}%, {1}% left.", [total, flt(100 - total, 2)]);
				else text = __("Total {0}%: {1}% too much.", [total, flt(total - 100, 2)]);
			}
			// the amount follows from the percentage
			const grid = frm.fields_dict.payment_schedule?.grid;
			const locked = yes ? 1 : 0;
			if (grid && (frm.__alt_amount_locked || 0) !== locked) {
				frm.__alt_amount_locked = locked;
				grid.update_docfield_property("payment_amount", "read_only", locked);
				grid.refresh();
			}
			const $table = frm.fields_dict.payment_schedule?.$wrapper;
			$table?.siblings(".alt-ms-total").remove();
			if (text && $table) {
				$('<div class="alt-ms-total"></div>').text(text).toggleClass("is-done", text === __(DONE)).insertBefore($table);
			}
		});
	}

	function set_amount(frm, row) {
		const total = flt(frm.doc.rounded_total || frm.doc.grand_total);
		const base = flt(frm.doc.base_rounded_total || frm.doc.base_grand_total);
		const portion = flt(row.invoice_portion) / 100;
		row.payment_amount = flt(total * portion, precision("payment_amount", row));
		row.base_payment_amount = flt(base * portion, precision("base_payment_amount", row));
		row.outstanding = row.payment_amount;
		row.base_outstanding = row.base_payment_amount;
	}

	// ERPNext's handler, also called by it when the date changes
	function wrap(frm) {
		const original = frm.cscript.payment_terms_template;
		if (!original || original.__alt) return;
		frm.cscript.payment_terms_template = function (...args) {
			const { template, date, doc } = frm.__alt_milestones || {};
			const rows = frm.doc.payment_schedule || [];
			const same = doc === frm.docname && template && template === frm.doc.payment_terms_template && rows.length;
			if (!same) {
				remember(frm);
				return original.apply(this, args);
			}
			by_user(template).then((yes) => {
				if (!yes) {
					remember(frm);
					return original.apply(this, args);
				}
				const days = moment(date_of(frm)).diff(moment(date), "days");
				rows.forEach((row) => {
					if (row.due_date && days) row.due_date = moment(row.due_date).add(days, "days").format("YYYY-MM-DD");
				});
				remember(frm);
				frm.refresh_field("payment_schedule");
			});
		};
		frm.cscript.payment_terms_template.__alt = true;
	}

	const events = {
		refresh(frm) {
			wrap(frm);
			if ((frm.doc.payment_schedule || []).length || !frm.doc.payment_terms_template) remember(frm);
			show_total(frm);
		},
		payment_terms_template(frm) {
			show_total(frm);
		},
	};
	for (const doctype of ["Quotation", "Sales Order", "Sales Invoice"]) frappe.ui.form.on(doctype, events);

	frappe.ui.form.on("Payment Schedule", {
		invoice_portion(frm, cdt, cdn) {
			const template = frm.doc.payment_terms_template;
			by_user(template).then((yes) => {
				const row = locals[cdt]?.[cdn];
				if (!yes || !row) return;
				set_amount(frm, row);
				frm.refresh_field("payment_schedule");
				show_total(frm);
			});
		},
		payment_schedule_remove: show_total,
		payment_schedule_add: show_total,
	});

	frappe.ui.form.on(TEMPLATE, {
		after_save(frm) {
			delete known[frm.docname];
		},
	});
})();
