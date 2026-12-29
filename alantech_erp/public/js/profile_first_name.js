// Employee profile (hrms employee_profile page, the Profile tab of an Employee): the private
// section's label names the employee by first name only: "Only Linsha and HR" and
// "Only Linsha and HR see this", not "Only Linsha Rachel Shabu and HR".
//
// hrms builds both labels with __("Only {0} and HR", [full name]) and its page files are not
// ours to change, so the name is swapped where those two strings are translated. The profile's
// components copy window.__ when their module first loads (`const __ = window.__`). Frappe loads
// that module only when the page first opens, well after this bundle, so they pick up this
// wrapper. Every other string goes straight through to Frappe's __ untouched.
//
// The first name is the Employee's First Name when the open Employee form is that person, else
// the first word of the full name (a colleague's profile opened from the page).
(function () {
	const LABELS = new Set(["Only {0} and HR", "Only {0} and HR see this"]);
	const orig = window.__;
	if (typeof orig !== "function" || orig.__al_first_name) return;

	function first_name(full) {
		const name = String(full || "").trim();
		const doc = window.cur_frm && cur_frm.doctype === "Employee" ? cur_frm.doc : null;
		if (doc && doc.first_name && (doc.employee_name || "").trim() === name) return doc.first_name.trim();
		return name.split(/\s+/)[0] || name;
	}

	function wrapped(txt, replace, context) {
		if (LABELS.has(txt) && Array.isArray(replace) && replace[0]) {
			replace = [first_name(replace[0]), ...replace.slice(1)];
		}
		return orig.call(this, txt, replace, context);
	}
	wrapped.__al_first_name = true;
	Object.assign(wrapped, orig);
	window.__ = wrapped;
})();
