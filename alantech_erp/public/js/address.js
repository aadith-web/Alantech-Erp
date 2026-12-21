// Address: the Address Title is filled from the party it is linked to (Address.validate, as the Address
// name is), so the field is not shown. Shown again only if a title is already set on the record.
//
// A new Address opened from a Lead / Customer carries the form it came from on the document (source_frm).
// Saving serialises the document, and that form refers back to itself, so the save froze. The reference
// moves to the form (frm.source_frm) and stays off the document, where it is never saved.
frappe.ui.form.on("Address", {
	refresh(frm) {
		frm.set_df_property("address_title", "hidden", frm.doc.address_title ? 0 : 1);
		if (frm.doc.source_frm) {
			frm.source_frm = frm.doc.source_frm;
			delete frm.doc.source_frm;
		}
	},
	before_save(frm) {
		if (frm.doc.source_frm) {
			frm.source_frm = frm.doc.source_frm;
			delete frm.doc.source_frm;
		}
	},
});
