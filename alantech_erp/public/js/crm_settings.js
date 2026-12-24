// CRM Settings > Lead Inactivity: says how many leads the chosen days would move at the next daily run,
// before the settings are saved (sales/lead_inactivity.py preview).
(() => {
	const show = frappe.utils.debounce((frm) => {
		const field = frm.get_field("alt_lead_inactivity");
		if (!field) return;
		const $box = $(field.wrapper);
		$box.find(".alt-lead-inactivity-preview").remove();
		if (!frm.doc.alt_lead_inactivity || !(frm.doc.alt_lead_inactive_days > 0)) return;
		frappe
			.xcall("alantech_erp.sales.lead_inactivity.preview", {
				days: frm.doc.alt_lead_inactive_days,
				warn: frm.doc.alt_lead_warning_days || 0,
			})
			.then((r) => {
				$box.find(".alt-lead-inactivity-preview").remove();
				$(`<div class="alt-lead-inactivity-preview small" style="margin-top:8px;font-weight:600"></div>`)
					.text(__("With these days: {0} leads move to Inactive at the next daily check, {1} leads are shown amber.", [r.move, r.warning]))
					.appendTo($box);
			})
			.catch(() => {});
	}, 300);

	frappe.ui.form.on("CRM Settings", {
		refresh: show,
		alt_lead_inactivity: show,
		alt_lead_inactive_days: show,
		alt_lead_warning_days: show,
	});
})();
