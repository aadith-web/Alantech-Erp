// Copyright (c) 2026, JincyTricta and contributors
// For license information, please see license.txt

const TEMPLATE_METHODS = "alantech_erp.alantech.doctype.notification_email_template.notification_email_template";

frappe.ui.form.on("Notification Email Template", {
	refresh(frm) {
		if (frm.is_new()) return;

		const help = frm.doc.__onload && frm.doc.__onload.variables_help;
		if (help) frm.get_field("variables_help").$wrapper.html(help);

		frm.add_custom_button(__("Preview"), () => {
			frappe.call({
				method: `${TEMPLATE_METHODS}.preview`,
				args: { key: frm.doc.key, subject: frm.doc.subject, message: frm.doc.message },
				callback(r) {
					const out = r.message;
					frappe.msgprint({
						title: __("Preview (sample values)"),
						indicator: "blue",
						wide: true,
						message: `<p><b>${frappe.utils.escape_html(out.subject)}</b></p><hr>${out.message}`,
					});
				},
			});
		});

		frm.add_custom_button(__("Reset to Default"), () => {
			frappe.confirm(
				__("Replace the subject and message with the built-in default wording?"),
				() => {
					frappe.call({
						method: `${TEMPLATE_METHODS}.get_defaults`,
						args: { key: frm.doc.key },
						callback(r) {
							frm.set_value("subject", r.message.subject);
							frm.set_value("message", r.message.message);
						},
					});
				}
			);
		}, __("Actions"));
	},
});
