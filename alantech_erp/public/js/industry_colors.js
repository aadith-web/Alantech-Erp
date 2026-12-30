// Industry in its colour (Industry Type > Colour, setup/industry_colors.py), as in Zoho CRM: a coloured label in
// the lists, a dot in the Industry dropdown and in the field. One style sheet, made from the colours.
(() => {
	const DOCTYPE = "Industry Type";
	const style = document.createElement("style");
	style.id = "alt-industry-colors";

	const css = (value) => String(value).replace(/["\\]/g, "\\$&").replace(/\n/g, " ");
	let known = null;
	const draw = (colors) => {
		known = colors || {};
		style.textContent = Object.entries(colors || {})
			.map(([name, color]) => {
				const n = css(name);
				return `[data-alt-industry="${n}"], .list-row [data-filter="industry,=,${n}"], a[data-doctype="${DOCTYPE}"][data-name="${n}"] { --alt-industry: ${color}; }`;
			})
			.join("\n");
		if (!style.isConnected) document.head.append(style);
	};
	const load = () => frappe.xcall("alantech_erp.setup.industry_colors.get_colors").then(draw, () => {});

	$(document).on("startup", load);
	if (frappe.app) load();
	frappe.ui.form.on(DOCTYPE, { after_save: load });

	const Link = frappe.ui.form.ControlLink;
	if (!Link) return;
	// the dot is for an industry only: none in an empty field, nor while a name is being typed
	const mark = (control, value) => {
		const shown = value && (!known || value in known) ? value : "";
		control.$input_area?.[0]?.setAttribute("data-alt-industry", shown);
	};
	const is_industry = (control) => control.df?.fieldtype === "Link" && control.df.options === DOCTYPE;

	// dropdown
	const setup = Link.prototype.setup_awesomeplete;
	Link.prototype.setup_awesomeplete = function (...args) {
		const out = setup.apply(this, args);
		if (is_industry(this) && this.awesomplete) {
			const item = this.awesomplete.item;
			this.awesomplete.item = function (row, ...rest) {
				const el = item.call(this, row, ...rest);
				const value = this.get_item?.(row.value)?.value || row.value;
				// not "Create a new" and "Advanced Search"
				if (value && !String(value).endsWith("__link_option")) el.dataset.altIndustry = value;
				return el;
			};
			const update = () => setTimeout(() => mark(this, this.$input.val()));
			this.$input.on("input change awesomplete-selectcomplete focus blur", update);
			this.$input_area.on("click", update); // the clear button empties the field without an event of its own
		}
		return out;
	};

	// field
	const set_input = Link.prototype.set_input_value;
	Link.prototype.set_input_value = function (value) {
		const out = set_input.call(this, value);
		if (is_industry(this)) mark(this, value);
		return out;
	};
})();
