// Employee Self Service > My Profile: the sidebar row links the Employee DocType (so the Employee
// form stays inside the ESS sidebar), but in the portal it opens the signed-in user's own record
// instead of the Employee list. `frappe.boot.alantech_employee` comes from
// alantech_erp/employee_self_service/boot.py; a user without an Employee keeps the list.
(function () {
	const SLUG = "employee-self-service";

	function myEmployee() {
		return (window.frappe && frappe.boot && frappe.boot.alantech_employee) || "";
	}

	// Only the portal's own URL: the Employee list opened from HR & Payroll is left alone.
	function inPortal() {
		return window.location.pathname.startsWith(`/desk/${SLUG}/`);
	}

	function openMine() {
		frappe.route_flags.replace_route = true;
		frappe.route_options = null;
		frappe.set_route("Form", "Employee", myEmployee());
	}

	// The sidebar row: go straight to the form, no list in between.
	document.addEventListener(
		"click",
		(e) => {
			const a = e.target.closest && e.target.closest("a[href]");
			if (!a || !myEmployee() || e.ctrlKey || e.metaKey || e.shiftKey) return;
			const url = new URL(a.href, window.location.origin);
			if (url.pathname.replace(/\/$/, "") !== `/desk/${SLUG}/employee`) return;
			e.preventDefault();
			e.stopImmediatePropagation();
			openMine();
		},
		true
	);

	// The same list reached another way (typed URL, reload, Back): replace it with the form.
	function onRoute() {
		const route = frappe.get_route();
		if (route[0] === "List" && route[1] === "Employee" && myEmployee() && inPortal()) openMine();
	}

	function bind() {
		if (window.frappe && frappe.router && frappe.router.on) {
			frappe.router.on("change", onRoute);
		} else {
			setTimeout(bind, 50);
		}
	}
	bind();
})();
