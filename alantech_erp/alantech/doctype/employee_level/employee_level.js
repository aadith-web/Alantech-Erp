// Employee Level: a level named L<n> (e.g. L13) always has Band B<n>.
// - Band is disabled for such levels and shows B<n> as soon as the Level is typed (each change
//   recomputes it, so a value taken mid-typing, e.g. B1 for "L1", never stays).
// - When B<n> is not in Employee Band yet, the helper text under Band says so; on save the
//   Band is sent empty (Frappe checks links before any server hook) and Employee Level.validate
//   creates B<n> and sets it.
// - Other names: Band is editable and required.
const ALT_NUMBERED = /^\s*l\s*(\d+)\s*$/i;

frappe.ui.form.on("Employee Level", {
	refresh(frm) {
		alt_numbered_band(frm);
	},
	level(frm) {
		alt_numbered_band(frm);
	},
	validate(frm) {
		// a band still to be created: the server makes and sets it (employee_level.py)
		if (frm.__alt_band_missing && ALT_NUMBERED.test(frm.doc.level || "")) frm.doc.band = null;
	},
});

function alt_numbered_band(frm) {
	const control = frm.get_field("band");
	const match = ALT_NUMBERED.exec(frm.doc.level || "");
	frm.__alt_band_missing = false;
	if (!match) {
		control.set_description("");
		return;
	}
	const band = `B${parseInt(match[1], 10)}`;
	if (frm.doc.band !== band) {
		// shown, not checked: the band may not exist yet
		frm.doc.band = band;
		frm.refresh_field("band");
	}
	frappe.db.exists("Employee Band", band).then((exists) => {
		if (frm.doc.band !== band) return; // the Level changed meanwhile
		frm.__alt_band_missing = !exists;
		control.set_description(
			exists ? __("Band follows the Level number.") : __("Band {0} will be created on save.", [band])
		);
	});
}
