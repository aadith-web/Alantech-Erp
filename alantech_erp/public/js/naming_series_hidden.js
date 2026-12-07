// Series (naming_series) never shown on a form: IDs come from the default series (setup/naming_series.py).
// The Property Setters hide the field, but ERPNext / HRMS form scripts show it again on new records
// (erpnext.toggle_naming_series: Employee, Customer, Supplier, Item, Lead, Stock Entry, every
// transaction...; HRMS Employee when HR Settings "Employee created by" is Naming Series; Serial and
// Batch Bundle). Those calls are neutralised here, for every form.
(() => {
	const FIELD = "naming_series";
	const Form = frappe.ui?.form?.Form;
	if (!Form || Form.prototype.__alt_series_hidden) return;
	Form.prototype.__alt_series_hidden = true;

	const names = (fnames) => (Array.isArray(fnames) ? fnames : [fnames]);
	const without = (fnames) => names(fnames).filter((f) => f !== FIELD);

	const { toggle_display, toggle_reqd, set_df_property } = Form.prototype;

	Form.prototype.toggle_display = function (fnames, show) {
		if (show && names(fnames).includes(FIELD)) {
			toggle_display.call(this, FIELD, false);
			fnames = without(fnames);
			if (!fnames.length) return;
		}
		return toggle_display.call(this, fnames, show);
	};

	Form.prototype.toggle_reqd = function (fnames, mandatory) {
		if (mandatory && names(fnames).includes(FIELD)) {
			toggle_reqd.call(this, FIELD, false);
			fnames = without(fnames);
			if (!fnames.length) return;
		}
		return toggle_reqd.call(this, fnames, mandatory);
	};

	Form.prototype.set_df_property = function (fieldname, property, value, ...rest) {
		if (fieldname === FIELD && !rest.length) {
			if (property === "hidden" && !cint(value)) value = 1;
			if (property === "reqd" && cint(value)) value = 0;
		}
		return set_df_property.call(this, fieldname, property, value, ...rest);
	};
})();
