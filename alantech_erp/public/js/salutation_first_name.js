// Salutation picked inside the First Name box (a dropdown before the name), not as its own field.
// The value is still saved in the standard salutation field, which stays hidden.
// Used by the Employee, Lead and Contact forms (employee.js, lead.js, contact.js): call it on refresh and on a
// salutation change.
frappe.provide("alantech");


(() => {
	const ORDER = ["Mr", "Mrs", "Ms", "Miss", "Dr", "Prof", "Mx", "Master", "Madam"];
	let salutations = null;
	let loading = null;

	function load() {
		loading ||= frappe.db.get_list("Salutation", { pluck: "name", limit: 0 }).then((names) => {
			const rank = (n) => {
				const i = ORDER.indexOf(n);
				return i === -1 ? ORDER.length : i;
			};
			salutations = (names || []).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
		});
		return loading;
	}

	alantech.salutation_in_first_name = function (frm) {
		// class on the form: the standard field stays hidden even when Frappe redraws the form
		frm.$wrapper?.addClass("alt-salutation-in-name");
		frm.toggle_display("salutation", false);
		const field = frm.fields_dict.first_name;
		if (!field || !field.$input) return;

		if (!salutations) {
			load().then(() => alantech.salutation_in_first_name(frm));
			return;
		}

		const $container = field.$input.parent();
		let $select = $container.find("select.alt-salutation");
		if (!$select.length) {
			$container.css({ display: "flex", gap: "var(--margin-xs, 4px)" });
			$select = $(`<select class="form-control alt-salutation" aria-label="${__("Salutation")}"
				style="width: auto; min-width: 84px; flex: 0 0 auto;"></select>`).prependTo($container);
			field.$input.css("flex", "1 1 auto");
			$select.on("change", () => frm.set_value("salutation", $select.val() || ""));
		}

		const current = frm.doc.salutation || "";
		const options = [...salutations];
		if (current && !options.includes(current)) options.push(current);
		$select.empty().append(`<option value="">${__("-None-")}</option>`);
		options.forEach((name) => $select.append($("<option>").val(name).text(__(name))));
		$select.val(current);

		$select.prop("disabled", !frm.get_perm(0, "write") || !!field.df.read_only);
	};

	// Loaded when the desk starts, so the dropdown is ready when a form opens (a first form opened in
	// a session used to show the standard Salutation field until the list had loaded)
	alantech.preload_salutations = load;

	// From the form's setup, before the first draw: the standard Salutation field never shows
	alantech.mark_salutation_form = (frm) => frm.$wrapper?.addClass("alt-salutation-in-name");
})();

// once the desk page is ready (frappe.ready exists only on website pages: calling it here threw and
// stopped every script after this one in alantech_desk_bundle.js)
$(() => alantech.preload_salutations());
// frappe.ready exists on website pages only: called here it threw, and none of the scripts after this one
// in alantech_desk_bundle.js ran (session timeout, Employee Self Service, sidebar)
$(document).on("app_ready", () => alantech.preload_salutations());
