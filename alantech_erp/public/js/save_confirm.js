// Save on a Draft document asks "Do you want to save the changes?" (Yes / No) first, on every form.
// * Wraps the click of the form header's Save button only. Ctrl+S clicks that same button, and forms
//   that set their own Save button (Leave Application...) go through the same Page function.
// * Yes runs the button's original click, so validation, mandatory checks and the server save are
//   Frappe's own. No (or closing the dialog) leaves the form as it was, still "Not Saved".
// * Only submittable DocTypes have a Draft state: masters and settings save directly, without asking.
//   Not asked either when there is nothing to save (Frappe shows "No changes in document").
// * Submit, Update, Cancel, Amend, workflow actions and frm.save() called by scripts are unchanged.
(() => {
	const Page = window.frappe?.ui?.Page;
	if (!Page?.prototype?.set_primary_action || Page.prototype.__alt_save_confirm) return;
	Page.prototype.__alt_save_confirm = true;

	let asking = false; // a double click must not open two dialogs

	const is_changed_draft = (page) => {
		const frm = window.cur_frm;
		return (
			frm?.page === page &&
			cint(frm.doc?.docstatus) === 0 &&
			!!frappe.model.is_submittable(frm.doctype) &&
			frm.is_dirty()
		);
	};

	const set_primary_action = Page.prototype.set_primary_action;
	Page.prototype.set_primary_action = function (label, click, ...rest) {
		const text = label && typeof label === "object" ? label.label : label;
		if (typeof click !== "function" || text !== __("Save")) {
			return set_primary_action.call(this, label, click, ...rest);
		}

		const page = this;
		const confirmed_click = function (btn, ...args) {
			if (!is_changed_draft(page)) return click.call(this, btn, ...args);
			if (asking) return;
			asking = true;
			frappe.confirm(
				__("Do you want to save the changes?"),
				() => {
					asking = false;
					// the button's busy state, as Frappe sets it after a direct click
					page.btn_disable_enable(btn, click.call(this, btn, ...args));
				},
				() => {
					asking = false;
				}
			);
		};
		return set_primary_action.call(this, label, confirmed_click, ...rest);
	};
})();
