// Country fields (Link to Country): the dropdown lists every country, not only the first ones (Afghanistan ...).
// Frappe asks the server for "Link Field Results Limit" rows (10, at most 50) and draws at most 99.
// Typing narrows the list to the matching countries. Other Link fields keep Frappe's behaviour.
(() => {
	const Link = frappe.ui.form.ControlLink;
	if (!Link || Link.prototype.alt_all_countries) return;
	Link.prototype.alt_all_countries = true;

	const ALL = 1000; // more than there are countries
	const is_country = (control) => control.df?.fieldtype === "Link" && control.df.options === "Country";

	const search_args = Link.prototype.get_search_args;
	Link.prototype.get_search_args = function (...args) {
		const out = search_args.apply(this, args);
		if (out && is_country(this)) out.page_length = ALL;
		return out;
	};

	const setup = Link.prototype.setup_awesomeplete;
	Link.prototype.setup_awesomeplete = function (...args) {
		const out = setup.apply(this, args);
		if (is_country(this) && this.awesomplete) {
			this.awesomplete.maxItems = ALL;
			// the full list is still loaded while a search is on its way: show only its matches.
			// "Create a new" and "Advanced Search" always stay
			this.awesomplete.filter = (item, text) => {
				const term = String(text || "").trim().toLowerCase();
				if (!term || String(item.value).endsWith("__link_option")) return true;
				return [item.label, item.value].some((v) => String(v || "").toLowerCase().includes(term));
			};
		}
		return out;
	};
})();
