// Customer quick entry (ERPNext / India Compliance): Tax Type Local -> GSTIN and the primary
// address are mandatory, so the GST address is created with the customer
// (alantech_erp/sales/customer.py). Overseas -> GST Category Overseas, no GSTIN.
// CRM-F04: Email and Mobile Number mandatory (mobile with its country code, unique per customer,
// sales/customer_unique.py); GSTIN optional for an Individual or GST Category Unregistered.
//
// India Compliance and ERPNext each set frappe.ui.form.CustomerQuickEntryForm, in app order; the
// property below wraps whichever class is set last, so this file can load before or after them.
(() => {
	frappe.provide("frappe.ui.form");

	const LOCAL_ONLY = "eval:doc.alt_tax_type=='Local'";
	// not for an Individual or a customer not registered under GST (GST Category Unregistered)
	const GSTIN_NEEDED = "eval:doc.alt_tax_type=='Local' && doc.customer_type!='Individual' && doc.gst_category!='Unregistered'";
	// ERPNext aliases (email_address / mobile_number), India Compliance and plain names
	const EMAIL_FIELDS = ["email_address", "_email_id", "email_id"];
	const MOBILE_FIELDS = ["mobile_number", "_mobile_no", "mobile_no"];
	// India Compliance names first, then ERPNext's own quick entry fields
	const GSTIN_FIELDS = ["_gstin", "gstin"];
	const ADDRESS_FIELDS = ["address_line1", "city", "state", "_pincode", "pincode", "country", "country_address"];

	function wrap(Base) {
		if (!Base || Base.__alt_tax_type) return Base;

		class AltCustomerQuickEntryForm extends Base {
			get_variant_fields() {
				const fields = super.get_variant_fields ? super.get_variant_fields() : [];
				for (const df of fields) {
					if (EMAIL_FIELDS.includes(df.fieldname)) df.reqd = 1;
					if (MOBILE_FIELDS.includes(df.fieldname)) {
						df.reqd = 1;
						// hint inside the empty box (the Phone field shows its country code beside it)
						df.placeholder = df.placeholder || __("Enter Mobile No");
						// country code picker (+91-9847012345), as on Employee Mobile
						if (df.fieldtype === "Data") {
							df.fieldtype = "Phone";
							delete df.options;
						}
					}
				}
				// India Compliance sets Customer Type from the 6th character of the GSTIN (C = Company,
				// F = Partnership, else Individual). Keep the type the user chose (Company by default).
				for (const df of fields) {
					if (df.fieldname !== "_gstin" || !df.onchange) continue;
					const original = df.onchange;
					const self = this;
					df.onchange = function () {
						const dialog = self.dialog;
						const type_field = `${self.doctype.toLowerCase()}_type`;
						const before = dialog && dialog.get_value(type_field);
						const result = original.apply(this, arguments);
						if (dialog && before) dialog.set_value(type_field, before);
						return result;
					};
				}
				return fields;
			}

			render_dialog() {
				super.render_dialog();
				const dialog = this.dialog;
				if (!dialog || !dialog.fields_dict.alt_tax_type) return;

				for (const fieldname of ADDRESS_FIELDS) {
					const field = dialog.fields_dict[fieldname];
					if (field) field.df.mandatory_depends_on = LOCAL_ONLY;
				}
				for (const fieldname of GSTIN_FIELDS) {
					const field = dialog.fields_dict[fieldname];
					if (field) field.df.mandatory_depends_on = GSTIN_NEEDED;
				}
				// the red asterisk is the "reqd" class on the label; setting df.reqd alone does not
				// change an already rendered label, so set the class too
				for (const fieldname of [...EMAIL_FIELDS, ...MOBILE_FIELDS]) {
					const field = dialog.fields_dict[fieldname];
					if (!field) continue;
					dialog.set_df_property(fieldname, "reqd", 1);
					if (field.label_area) $(field.label_area).addClass("reqd");
				}
				const customer_type = dialog.fields_dict.customer_type;
				if (customer_type) {
					const previous_type = customer_type.df.onchange;
					customer_type.df.onchange = function () {
						if (previous_type) previous_type.apply(this, arguments);
						dialog.refresh_dependency();
					};
				}
				for (const fieldname of GSTIN_FIELDS) {
					const field = dialog.fields_dict[fieldname];
					if (field) field.df.depends_on = "eval:doc.alt_tax_type!='Overseas'";
				}

				const gst_category = dialog.fields_dict.gst_category;
				if (gst_category) {
					const previous_category = gst_category.df.onchange;
					gst_category.df.onchange = function () {
						if (previous_category) previous_category.apply(this, arguments);
						dialog.refresh_dependency();
					};
				}

				const tax_type = dialog.fields_dict.alt_tax_type;
				const previous = tax_type.df.onchange;
				tax_type.df.onchange = function () {
					if (previous) previous.apply(this, arguments);
					const value = dialog.get_value("alt_tax_type");
					if (dialog.fields_dict.gst_category) {
						if (value === "Overseas") dialog.set_value("gst_category", "Overseas");
						else if (value === "Local" && ["", "Overseas"].includes(dialog.get_value("gst_category") || ""))
							dialog.set_value("gst_category", "Registered Regular");
					}
					if (value === "Overseas") {
						for (const fieldname of GSTIN_FIELDS) {
							if (dialog.fields_dict[fieldname]) dialog.set_value(fieldname, "");
						}
					}
					dialog.refresh_dependency();
				};
				dialog.refresh_dependency();
			}
		}
		AltCustomerQuickEntryForm.__alt_tax_type = true;
		return AltCustomerQuickEntryForm;
	}

	let current = wrap(frappe.ui.form.CustomerQuickEntryForm);
	Object.defineProperty(frappe.ui.form, "CustomerQuickEntryForm", {
		configurable: true,
		enumerable: true,
		get: () => current,
		set: (value) => {
			current = wrap(value);
		},
	});
})();
