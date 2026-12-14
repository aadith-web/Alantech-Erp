// Address quick entry ("New Address" dialog, India Compliance): Country, State and City in that order.
// The three fields take the places the City, State and Country already have in the dialog, so the
// layout stays as it is; only their order changes. Set the same way as customer_quick_entry.js:
// the wrapper applies to whichever AddressQuickEntryForm class is set last.
(() => {
	frappe.provide("frappe.ui.form");

	const COUNTRY_STATE_CITY = ["country", "state", "city"];

	function wrap(Base) {
		if (!Base || Base.__alt_country_first) return Base;

		class AltAddressQuickEntryForm extends Base {
			get_address_fields() {
				const fields = super.get_address_fields ? super.get_address_fields() : [];
				// Postal Code (_pincode) is optional: no required flag, no conditional requirement
				for (const field of fields) {
					if (field.fieldname === "_pincode") {
						field.reqd = 0;
						delete field.mandatory_depends_on;
					}
				}
				const slots = COUNTRY_STATE_CITY.map((name) => fields.findIndex((f) => f.fieldname === name));
				if (slots.some((i) => i < 0)) return fields;
				// the three fields as they are now, by name (country, state, city)
				const picked = slots.map((i) => fields[i]);
				// written into the positions in ascending order: country takes the first, city the last
				const ascending = [...slots].sort((a, b) => a - b);
				ascending.forEach((slot, k) => {
					fields[slot] = picked[k];
				});
				return fields;
			}
		}
		AltAddressQuickEntryForm.__alt_country_first = true;
		return AltAddressQuickEntryForm;
	}

	let current = wrap(frappe.ui.form.AddressQuickEntryForm);
	Object.defineProperty(frappe.ui.form, "AddressQuickEntryForm", {
		configurable: true,
		enumerable: true,
		get: () => current,
		set: (value) => {
			current = wrap(value);
		},
	});
})();
