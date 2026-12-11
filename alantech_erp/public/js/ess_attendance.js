// Employee Self Service portal (/desk/employee-self-service/attendance), Attendance:
//   - no "Add Attendance" / "Create" and no "Mark Attendance" (HRMS's bulk marking): attendance
//     comes from the employee's check-ins (Session Log) or from HR;
//   - a "Check In" / "Check Out" button instead: one Employee Checkin for the signed-in user's
//     employee, now. The next punch type comes from api.checkin_reminder.get_current_employee and
//     the IN/OUT sequence rules stay on the server (setup/checkin_validation.py), as for the home
//     page reminder (checkin_reminder.js).
// Outside the portal the Attendance list is unchanged (HR keeps Add and Mark Attendance).
(function () {
	const DOCTYPE = "Attendance";
	const API = "alantech_erp.api.checkin_reminder.";
	const PORTAL_CLASS = "alt-ess-portal";

	function inPortal() {
		return window.location.pathname.startsWith("/desk/employee-self-service/");
	}

	// HR-only buttons hidden in the portal, portal-only ones outside it. Frappe's "hide" class:
	// alantech_branding's toolbar shows every adopted button but those with .hide / [hidden].
	function markBody() {
		const portal = inPortal();
		if (document.body) document.body.classList.toggle(PORTAL_CLASS, portal);
		document.querySelectorAll(".alt-ess-hide").forEach((b) => b.classList.toggle("hide", portal));
		document.querySelectorAll(".alt-ess-only").forEach((b) => b.classList.toggle("hide", !portal));
	}

	function patchCanCreate() {
		if (!frappe.model || !frappe.model.can_create) return setTimeout(patchCanCreate, 50);
		const original = frappe.model.can_create;
		if (original.__altEssAttendance) return;
		const patched = function (doctype) {
			if (doctype === DOCTYPE && inPortal()) return false;
			return original.apply(this, arguments);
		};
		Object.assign(patched, original, { __altEssAttendance: true });
		frappe.model.can_create = patched;
	}

	// HRMS adds "Mark Attendance" once, when the list is made (attendance_list.js onload): the button
	// is tagged here so it can be hidden in the portal and shown again in HR & Payroll
	const HR_ONLY = ["Mark Attendance"];
	function patchInnerButton() {
		const Page = frappe.ui && frappe.ui.Page;
		if (!Page) return setTimeout(patchInnerButton, 50);
		if (Page.prototype.add_inner_button.__altEss) return;
		const original = Page.prototype.add_inner_button;
		Page.prototype.add_inner_button = function (label) {
			const $btn = original.apply(this, arguments);
			if ($btn && $btn.addClass && HR_ONLY.map((l) => __(l)).includes(label)) {
				$btn.addClass("alt-ess-hide").toggleClass("hide", inPortal());
			}
			return $btn;
		};
		Page.prototype.add_inner_button.__altEss = true;
	}

	function setButton(list, tries = 0) {
		markBody();
		if (!inPortal() || !frappe.boot.alantech_employee) return;
		// the first show() runs inside the list's constructor, before its page is made
		if (!list.page) return tries < 40 && setTimeout(() => setButton(list, tries + 1), 100);
		frappe.xcall(API + "get_current_employee").then((emp) => {
			if (!emp) return;
			const label = emp.log_type === "OUT" ? __("Check Out") : __("Check In");
			if (list.__alt_punch_btn) list.__alt_punch_btn.remove();
			list.__alt_punch_btn = list.page
				.add_inner_button(label, () => punch(list, emp))
				.addClass("alt-ess-only btn-primary");
			markBody();
		});
	}

	function punch(list, emp) {
		const label = emp.log_type === "OUT" ? __("Check Out") : __("Check In");
		const now = frappe.datetime.now_datetime();
		frappe.confirm(__("{0} now ({1})?", [label, frappe.datetime.str_to_user(now)]), () => {
			frappe
				.xcall("frappe.client.insert", {
					doc: { doctype: "Employee Checkin", employee: emp.employee, log_type: emp.log_type, time: now },
				})
				.then(() => {
					frappe.show_alert({
						message: emp.log_type === "OUT" ? __("Checked out") : __("Checked in"),
						indicator: "green",
					});
					setButton(list);
					list.refresh();
				});
		});
	}

	function patchList() {
		const ListView = frappe.views && frappe.views.ListView;
		if (!ListView) return setTimeout(patchList, 50);
		if (ListView.prototype.__altEssAttendance) return;
		ListView.prototype.__altEssAttendance = true;
		const show = ListView.prototype.show;
		ListView.prototype.show = function (...args) {
			const out = show.apply(this, args);
			markBody();
			if (this.doctype === DOCTYPE) setButton(this);
			return out;
		};
	}

	patchCanCreate();
	patchInnerButton();
	patchList();
	markBody();
	$(document).on("page-change", markBody);
	window.addEventListener("popstate", markBody);
})();
