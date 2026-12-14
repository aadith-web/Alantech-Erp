// Phone fields (e.g. Employee Mobile): the country code picker would not open on a saved record.
// Frappe's ControlPhone.make_input is async and runs again when the field refreshes before it has
// finished, which builds a second picker and binds the flag's click twice: one click opens the
// picker and the second closes it again. Build the input once.
(() => {
	const ControlPhone = frappe.ui.form.ControlPhone;
	if (!ControlPhone) return;
	const make_input = ControlPhone.prototype.make_input;
	ControlPhone.prototype.make_input = function () {
		if (!this.alt_making_input) {
			this.alt_making_input = make_input.call(this).then(() => alt_digits_only(this));
		}
		return this.alt_making_input;
	};
})();

// Mobile No fields of Lead, Customer and Employee take digits and spaces only: a letter or a symbol
// is not typed (keypress) and is removed if it arrives by paste or autofill (input).
const ALT_DIGIT_PHONE_FIELDS = {
	Lead: ["mobile_no", "whatsapp_no"],
	Customer: ["mobile_no"],
	Employee: ["cell_number"],
};

function alt_digits_only(control) {
	const fields = ALT_DIGIT_PHONE_FIELDS[control.df.parent] || [];
	if (!control.$input || !fields.includes(control.df.fieldname)) return;
	control.$input
		.off("keypress.alt_digits input.alt_digits")
		.on("keypress.alt_digits", (e) => {
			if (e.ctrlKey || e.metaKey || e.altKey || !e.key || e.key.length !== 1) return;
			if (!/[0-9 ]/.test(e.key)) e.preventDefault();
		})
		.on("input.alt_digits", () => {
			const clean = control.$input.val().replace(/[^0-9 ]/g, "");
			if (clean !== control.$input.val()) control.$input.val(clean);
		});
}
