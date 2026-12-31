// Kanban board settings: the "Column Field" (and the other field pickers) list field names only. Show each
// field's label instead, e.g. "Deal Stage" rather than "alt_deal_stage". Only the text shown changes; the saved
// value is still the field name. Frappe's own dropdown is left as it is; this only relabels it on screen.
(function initAlantechKanbanFieldLabels() {
	if (window.__alantechKanbanFieldLabels) return;
	window.__alantechKanbanFieldLabels = true;

	const SELECTS = 'select[data-fieldname="field_name"], select[name="field_name"]';

	function doctype_from_route() {
		const route = frappe.get_route ? frappe.get_route() : [];
		// e.g. ["List", "Opportunity", "Kanban", "Opportunity Pipeline"]
		return route && route.length > 1 ? route[1] : null;
	}

	function relabel() {
		const doctype = doctype_from_route();
		if (!doctype || !frappe.get_meta) return;
		const meta = frappe.get_meta(doctype);
		if (!meta) return;
		document.querySelectorAll(SELECTS).forEach((select) => {
			[...select.options].forEach((option) => {
				// only the options that still show the field name
				if (!option.value || option.text !== option.value) return;
				const df = meta.fields.find((f) => f.fieldname === option.value);
				if (df && df.label) option.text = __(df.label);
			});
		});
	}

	let scheduled = false;
	const schedule = () => {
		if (scheduled || frappe.get_route?.()?.[0] !== "List") return; // only there; a form changes hundreds of times
		scheduled = true;
		// a timer, not requestAnimationFrame (which pauses in a background tab)
		setTimeout(() => {
			scheduled = false;
			try {
				relabel();
			} catch (e) {
				console.warn("Kanban field labels", e);
			}
		}, 30);
	};

	// the Kanban settings dialog is built on demand, so watch for it
	new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
})();
