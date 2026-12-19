// Loader for Add Employee. From the click on New (frappe.new_doc("Employee")) Frappe's own freeze
// (the site's loader) covers the page until the new Employee form has drawn. The form's refresh
// releases it (employee.js calls alt_release_employee_open_loader); a timeout releases it too, so a
// failed open never leaves the page frozen.
(function initEmployeeOpenLoader() {
	if (window.__alantechEmployeeOpenLoader) return;
	window.__alantechEmployeeOpenLoader = true;

	let timer = null;
	let held = false;

	function release() {
		clearTimeout(timer);
		timer = null;
		if (!held) return;
		held = false;
		frappe.dom.unfreeze();
	}

	const native = frappe.new_doc;
	frappe.new_doc = function (doctype, ...rest) {
		if (doctype === "Employee" && !held) {
			held = true;
			frappe.dom.freeze(__("Opening new employee..."));
			timer = setTimeout(release, 15000);
		}
		return native.call(this, doctype, ...rest);
	};

	window.alt_release_employee_open_loader = release;
})();
