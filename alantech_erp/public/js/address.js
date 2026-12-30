// Address: the Address Title is filled from the party it is linked to (Address.validate, as the Address
// name is), so the field is not shown. Only an Address that belongs to nobody needs it typed: its name comes from it.
//
// Address Type: Billing and Shipping only. An Address saved with another type keeps it, and it stays in its list.
//
// A new Address opened from a Lead / Customer carries the form it came from on the document (source_frm).
// Saving serialises the document, and that form refers back to itself, so the save froze. The reference
// moves to the form (frm.source_frm) and stays off the document, where it is never saved.
frappe.ui.form.on("Address", {
	refresh(frm) {
		frm.set_df_property("address_title", "hidden", (frm.doc.links || []).some((l) => l.link_name) ? 1 : 0);
		const types = ["Billing", "Shipping"];
		if (!frm.is_new() && frm.doc.address_type && !types.includes(frm.doc.address_type)) types.push(frm.doc.address_type);
		frm.set_df_property("address_type", "options", types);
		if (frm.doc.source_frm) {
			frm.source_frm = frm.doc.source_frm;
			delete frm.doc.source_frm;
		}
		alt_fill_from_party(frm);
	},
	before_save(frm) {
		if (frm.doc.source_frm) {
			frm.source_frm = frm.doc.source_frm;
			delete frm.doc.source_frm;
		}
	},
});

// A new Address starts with the company's country (India). Opened from a Lead it takes the Lead's country, and
// its address too while the Lead has no Address yet; from an Overseas Customer, the country of its Lead.
// Once per new Address, so what the user changes afterwards stays.
async function alt_fill_from_party(frm) {
	const link = frappe.dynamic_link;
	if (!frm.is_new() || frm._alt_filled === frm.doc.name || !link || !link.doc) return;
	const linked = (frm.doc.links || []).some((l) => l.link_doctype === link.doctype && l.link_name === link.doc.name);
	if (!linked) return;
	frm._alt_filled = frm.doc.name;

	const party = link.doc;
	let values = {};
	if (link.doctype === "Lead") {
		const first = !((party.__onload && party.__onload.addr_list) || []).length;
		values = first
			? { country: party.country, address_line1: party.address_line1, city: party.city, state: party.state }
			: { country: party.country };
	} else if (link.doctype === "Customer" && party.alt_tax_type === "Overseas") {
		if (party.lead_name) {
			const { message } = await frappe.db.get_value("Lead", party.lead_name, "country");
			values.country = message && message.country;
		}
		if (values.country === "India") values.country = null;
		// not known: empty, for the user to choose; an Overseas customer's address cannot be in India
		if (!values.country && frm.doc.country === "India") await frm.set_value("country", "");
	}
	// country first: India Compliance sets GST Category and the list of states from it
	for (const field of ["country", "address_line1", "city", "state"]) {
		if (values[field] && (field === "country" || !frm.doc[field])) await frm.set_value(field, values[field]);
	}
}
