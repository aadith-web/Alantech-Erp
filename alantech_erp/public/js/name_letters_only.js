// Person names take the letters A-Z / a-z only, and spaces ("Mohammed Rizwan", "V S"): a digit or
// symbol is not typed (keypress) and is removed if it arrives by paste or autofill (input).
// The server checks again on save (setup/person_names.py).
// Customer Name: only for an Individual; a company name is not restricted ("3M India", "Smith & Co.").
(() => {
	const ControlData = frappe.ui.form.ControlData;
	if (!ControlData) return;

	const PERSON = ["first_name", "middle_name", "last_name"];
	const NAME_FIELDS = {
		Employee: PERSON,
		Lead: PERSON,
		User: PERSON,
		Contact: PERSON,
		Customer: [...PERSON, "customer_name"],
	};
	// contact names in India Compliance's Customer quick entry (fields without a parent)
	const QUICK_ENTRY_FIELDS = ["map_to_first_name", "map_to_last_name"];
	const NOT_ALLOWED = /[^A-Za-z ]/g;

	const is_name_field = ({ parent, fieldname }) =>
		(NAME_FIELDS[parent] || []).includes(fieldname) || (!parent && QUICK_ENTRY_FIELDS.includes(fieldname));

	function applies(control) {
		if (control.df.fieldname !== "customer_name") return true;
		const doc = control.frm?.doc || control.layout?.get_values?.(true) || control.layout?.doc || {};
		return doc.customer_type === "Individual";
	}

	const make_input = ControlData.prototype.make_input;
	ControlData.prototype.make_input = function () {
		const result = make_input.apply(this, arguments);
		if (this.$input && is_name_field(this.df)) letters_only(this);
		return result;
	};

	function letters_only(control) {
		const clean = () => {
			const input = control.$input.get(0);
			const value = input.value.replace(NOT_ALLOWED, "");
			if (value === input.value || !applies(control)) return;
			const pos = input.value.slice(0, input.selectionStart).replace(NOT_ALLOWED, "").length;
			input.value = value;
			input.setSelectionRange(pos, pos);
		};
		control.$input
			.off(".alt_letters")
			.on("keypress.alt_letters", (e) => {
				if (e.ctrlKey || e.metaKey || e.altKey || !e.key || e.key.length !== 1) return;
				if (e.key.replace(NOT_ALLOWED, "") === "" && applies(control)) e.preventDefault();
			})
			// text still being composed (Arabic, Hindi ... keyboards) is cleaned once it is complete
			.on("input.alt_letters", (e) => !e.originalEvent?.isComposing && clean())
			.on("compositionend.alt_letters", clean);
	}
})();
