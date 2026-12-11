// Employee Self Service portal (/desk/employee-self-service/note): Note is shown as
// "Announcements" and is read-only there.
//   - no "Add Note" / "Create": announcements are posted by HR (frappe.model.can_create is false);
//     the same for Training Event (Training): HR schedules the training, the employee only sees it;
//   - the page title is "Announcements" (alantech_branding's window.alt_page_overrides) and the
//     doctype name reads "Announcement" in the list's texts (empty state, count, breadcrumb).
// Outside the portal Note keeps its own name and buttons.
(function () {
	const DOCTYPE = "Note";
	const SINGULAR = "Announcement";
	const NO_CREATE = [DOCTYPE, "Training Event"]; // no Add in the portal

	function inPortal() {
		return window.location.pathname.startsWith("/desk/employee-self-service/");
	}

	function patchCanCreate() {
		if (!frappe.model || !frappe.model.can_create) return setTimeout(patchCanCreate, 50);
		const original = frappe.model.can_create;
		if (original.__altEssNote) return;
		const patched = function (doctype) {
			if (NO_CREATE.includes(doctype) && inPortal()) return false;
			return original.apply(this, arguments);
		};
		Object.assign(patched, original, { __altEssNote: true });
		frappe.model.can_create = patched;
	}
	patchCanCreate();

	function patchTranslate() {
		const original = window.__;
		if (typeof original !== "function") return setTimeout(patchTranslate, 50);
		if (original.__altEssNote) return;
		const patched = function (txt) {
			if (txt === DOCTYPE && inPortal()) return __orig(SINGULAR);
			return original.apply(this, arguments);
		};
		const __orig = (t) => original(t);
		Object.assign(patched, original, { __altEssNote: true });
		window.__ = patched;
	}
	patchTranslate();

	// a list view is made once and reused from HR & Payroll to the portal: Frappe stores
	// can_create on it when it is made, so it is asked again each time (empty-state "Create")
	function patchListCanCreate() {
		const Base = frappe.views && frappe.views.BaseList;
		if (!Base) return setTimeout(patchListCanCreate, 50);
		if (Object.getOwnPropertyDescriptor(Base.prototype, "can_create")) return;
		Object.defineProperty(Base.prototype, "can_create", {
			configurable: true,
			get() {
				return !!this.__alt_can_create && frappe.model.can_create(this.doctype);
			},
			set(value) {
				this.__alt_can_create = value;
			},
		});
	}
	patchListCanCreate();

	window.alt_page_overrides = window.alt_page_overrides || {};
	window.alt_page_overrides[DOCTYPE] = () =>
		inPortal()
			? { title: __("Announcements"), subtitle: __("Company announcements and notices") }
			: null;
})();
