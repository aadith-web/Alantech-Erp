// Contact: emails and numbers in one table (setup/contact_rows.py fills it on load and saves it to Frappe's
// two tables). A new contact starts with one primary row; only one row is primary.
frappe.ui.form.on("Contact", {
	// Salutation inside the First Name box, as on the Lead (salutation_first_name.js)
	setup: (frm) => alantech.mark_salutation_form(frm),
	refresh: (frm) => alantech.salutation_in_first_name(frm),
	salutation: (frm) => alantech.salutation_in_first_name(frm),

	onload(frm) {
		if (!frm.is_new() || !frm.fields_dict.alt_contact_rows || (frm.doc.alt_contact_rows || []).length) return;
		const emails = (frm.doc.email_ids || []).filter((r) => r.email_id);
		const phones = (frm.doc.phone_nos || []).filter((r) => r.phone);
		// values another form already put on the new contact
		for (let i = 0; i < Math.max(1, emails.length, phones.length); i++) {
			frm.add_child("alt_contact_rows", {
				email_id: emails[i]?.email_id,
				phone: phones[i]?.phone,
				is_primary: i ? 0 : 1,
			});
		}
		frm.refresh_field("alt_contact_rows");
	},
	// first row: both; other rows: at least one. The server checks the same (check_rows)
	validate(frm) {
		if (!frm.fields_dict.alt_contact_rows) return;
		const rows = frm.doc.alt_contact_rows || [];
		const problems = [];
		(rows.length ? rows : [{}]).forEach((row, i) => {
			const email = (row.email_id || "").trim();
			const phone = (row.phone || "").trim();
			if (i === 0) {
				const missing = [!email && __("Email ID"), !phone && __("Contact Number")].filter(Boolean);
				if (missing.length) problems.push(__("Row 1: enter {0}.", [missing.join(` ${__("and")} `).bold()]));
			} else if (!email && !phone) {
				problems.push(__("Row {0}: enter an Email ID or a Contact Number, or delete the row.", [i + 1]));
			}
		});
		if (!problems.length) return;
		frappe.validated = false;
		frappe.msgprint({
			title: __("Email and Contact Number Required"),
			message: problems.join("<br>"),
			indicator: "red",
		});
	},
});

frappe.ui.form.on("Contact Email Number", {
	is_primary(frm, cdt, cdn) {
		if (!locals[cdt][cdn].is_primary) return;
		for (const row of frm.doc.alt_contact_rows || []) {
			if (row.name !== cdn && row.is_primary) frappe.model.set_value(cdt, row.name, "is_primary", 0);
		}
	},
	alt_contact_rows_add(frm, cdt, cdn) {
		if ((frm.doc.alt_contact_rows || []).length === 1) frappe.model.set_value(cdt, cdn, "is_primary", 1);
	},
});
