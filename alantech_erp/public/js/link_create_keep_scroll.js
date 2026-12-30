// "Create a new ..." in a Link field: after Save the form stays where it was, on the same field.
// For every Link / Dynamic Link field of every form (patched once, on the shared Link control), both with
// the quick entry dialog and with the full form in the drawer (form_drawer.js, loaded before this file).
//
// Frappe notes $(document).scrollTop() when the field opens the new record and scrolls back to it after Save.
// The desk's document never scrolls (.main-section or the drawer does), so that was always 0: the top.
// * The real position is noted here instead: the scroll offset and where the field is on screen.
// * After Save it is held until the form has settled (the value's fetches, refresh, focus), because each
//   of those can move it. The first wheel, touch, click or key of the user ends that at once.
// * Only the scroll is touched. Setting the value stays with Frappe's update_calling_link.
(() => {
	const ControlLink = frappe.ui.form.ControlLink;
	const native_update = frappe.ui.form.update_calling_link;
	if (!ControlLink || !native_update || ControlLink.prototype.alt_keeps_scroll) return;
	ControlLink.prototype.alt_keeps_scroll = true;

	const SETTLE = 800; // ms without a pending request after the value is set
	const LIMIT = 5000; // ms after the value is set: never held longer
	const USER_EVENTS = ["wheel", "touchstart", "mousedown", "keydown"];

	const drawer_of = (frm) => $(frm.wrapper).closest(".page-container.alt-drawer")[0];
	const scroller_of = (frm) => drawer_of(frm) || document.querySelector(".main-section");
	const is_shown = (el) => !!el?.getClientRects().length;

	// the field, or its table for a field in a row (rows are drawn again on refresh)
	const anchor_of = (field) => {
		const table = field.doc?.parentfield && field.frm.fields_dict[field.doc.parentfield];
		return (table || field).$wrapper?.[0];
	};
	const offset_in = (scroller, el) => el.getBoundingClientRect().top - scroller.getBoundingClientRect().top;

	const note_place = (field) => {
		const { frm } = field;
		const scroller = scroller_of(frm);
		const anchor = anchor_of(field);
		if (!scroller) return null;
		const accordion = frm.layout?.at_accordion; // alantech_branding formAccordion.js
		return {
			frm,
			docname: frm.docname,
			anchor,
			top: scroller.scrollTop,
			offset: is_shown(anchor) ? offset_in(scroller, anchor) : null,
			tabs: accordion ? frm.layout.tabs.filter((tab) => accordion.isOpen(tab)) : [],
			sections: (frm.layout?.sections || []).filter((s) => s.head && s.body && !s.is_collapsed()),
		};
	};

	// A new record of the form's own DocType (Employee > Reports To) uses the same form, which then closes
	// its sections: open again those that were open
	const reopen = ({ frm, tabs, sections }) => {
		const accordion = frm.layout.at_accordion;
		tabs.forEach((tab) => accordion.setOpen(tab, true));
		sections.forEach((section) => {
			if (!section.is_collapsed()) return;
			if (section.at_acc) accordion.collapseSub(section, false);
			else section.collapse(false);
			section.expanded_by_user = true;
		});
	};

	const put_back = (place) => {
		const scroller = scroller_of(place.frm);
		if (!scroller) return;
		$(scroller).stop(true); // a scroll animation of Frappe, on its way to the top
		if (place.offset !== null && !is_shown(place.anchor)) reopen(place);
		// by the field, as the content above it can have become taller or shorter
		const top =
			place.offset !== null && is_shown(place.anchor)
				? scroller.scrollTop + offset_in(scroller, place.anchor) - place.offset
				: place.top;
		if (Math.abs(scroller.scrollTop - top) >= 1) scroller.scrollTop = top;
	};

	const on_screen = ({ frm, docname }) =>
		window.cur_frm === frm && frm.docname === docname && frappe.get_route()?.[2] === docname && is_shown(frm.wrapper);

	let release = null; // ends the current hold

	// saving: the promise of update_calling_link
	const hold = (place, saving) => {
		release?.();
		let active = true;
		let arrived = false;
		let done_at = null;
		let busy_at = 0;

		const end = () => {
			active = false;
			USER_EVENTS.forEach((type) => window.removeEventListener(type, on_user, true));
			if (release === end) release = null;
		};
		const on_user = (e) => e.isTrusted && arrived && end();
		USER_EVENTS.forEach((type) => window.addEventListener(type, on_user, { capture: true, passive: true }));
		release = end;

		saving.then(() => (done_at = busy_at = performance.now()), end);

		const step = () => {
			if (!active) return;
			if (on_screen(place)) {
				arrived = true;
				put_back(place);
			} else if (arrived) {
				return end(); // the user is on another page by now
			}
			const now = performance.now();
			if (frappe.request.ajax_count) busy_at = now;
			if (done_at !== null && (now - busy_at > SETTLE || now - done_at > LIMIT)) return end();
			requestAnimationFrame(step);
		};
		step();
	};

	const new_doc = ControlLink.prototype.new_doc;
	ControlLink.prototype.new_doc = function (...args) {
		const place = this.frm ? note_place(this) : null;
		const out = new_doc.apply(this, args);
		const link = frappe._from_link;
		if (place && link?.field_obj === this) {
			link.alt_place = place;
			// Frappe's own scroll back, in the drawer: to the real position, so it has nothing to do
			if (drawer_of(this.frm)) link.scrollY = place.top;
		}
		return out;
	};

	frappe.ui.form.update_calling_link = function (...args) {
		const place = frappe._from_link?.alt_place;
		const saving = Promise.resolve(native_update.apply(this, args));
		// Frappe leaves _from_link in place when the saved record is not the one the field asked for
		if (place) hold(place, saving);
		return saving;
	};
})();
