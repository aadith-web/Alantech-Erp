// Quotation, Sales Order, Delivery Note, Sales Invoice: problems with the customer's address and phone
// numbers are shown at the top of the form as soon as the customer, address or contact is picked, and not
// only at saving or submitting (alantech_erp/sales/party_check.py). Checked again when the user comes back
// to this browser tab, e.g. after correcting the customer in another one.
(() => {
	if (window.__alt_party_check) return;
	window.__alt_party_check = true;

	const PARTY = { Quotation: "party_name", "Sales Order": "customer", "Delivery Note": "customer", "Sales Invoice": "customer" };
	const FIELDS = ["customer_address", "shipping_address_name", "contact_person", "contact_mobile", "contact_phone"];

	function clear(frm) {
		if (frm.__alt_party_msg) frm.__alt_party_msg.remove();
		frm.__alt_party_msg = null;
	}

	function draw(frm, result) {
		clear(frm);
		const { stops = [], notes = [] } = result || {};
		if (!stops.length && !notes.length) return;
		// the texts are HTML made by the server (names escaped); links open in a new tab, the form stays
		const list = (items) => `<ul style="margin:4px 0 0;padding-inline-start:18px">${items.map((i) => `<li>${i}</li>`).join("")}</ul>`;
		const html = (stops.length ? `<b>${result.title}</b>${list(stops)}` : "")
			+ (notes.length ? `<div style="margin-top:${stops.length ? 6 : 0}px"><b>${__("Please check:")}</b>${list(notes)}</div>` : "");
		frm.__alt_party_msg = frm.layout.show_message(`<div class="alt-party-check">${html}</div>`, stops.length ? "red" : "orange");
		$(frm.__alt_party_msg).find("a").attr({ target: "_blank", rel: "noopener" });
	}

	function check(frm) {
		const field = PARTY[frm.doctype];
		if (!field || !frm.layout) return;
		const party = frm.doc[field];
		const party_type = frm.doctype === "Quotation" ? frm.doc.quotation_to : "Customer";
		if (frm.doc.docstatus !== 0 || !party || !["Customer", "Lead"].includes(party_type)) return clear(frm);
		const args = { doctype: frm.doctype, party, party_type };
		FIELDS.forEach((f) => frm.doc[f] && (args[f] = frm.doc[f]));
		const seq = (frm.__alt_party_seq = (frm.__alt_party_seq || 0) + 1);
		const docname = frm.docname;
		frappe
			.xcall("alantech_erp.sales.party_check.get_party_problems", args)
			// a newer check is on its way, or another document was opened
			.then((result) => seq === frm.__alt_party_seq && docname === frm.docname && draw(frm, result))
			.catch(() => {});
	}

	// picking a customer fills the address and contact one after the other: one check when it settles
	const later = frappe.utils.debounce(() => window.cur_frm && PARTY[cur_frm.doctype] && check(cur_frm), 600);

	Object.entries(PARTY).forEach(([doctype, field]) => {
		const events = { refresh: later, [field]: later };
		FIELDS.forEach((f) => (events[f] = later));
		frappe.ui.form.on(doctype, events);
	});

	document.addEventListener("visibilitychange", () => {
		if (!document.hidden && window.cur_frm?.__alt_party_msg) later();
	});
})();
