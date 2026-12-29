// Leave Allocation: HRMS's "View Ledger" and "View Leave Balance" buttons are rows of Bulk Actions,
// not separate toolbar buttons. HRMS adds them on refresh as before (same checks and handlers,
// hrms/public/js/utils/leave_utils.js): its buttons are only hidden, and each row clicks its button.
// For administrators bulk_menus.js adds Menus as the last row of the same Bulk Actions.
frappe.ui.form.on("Leave Allocation", {
	refresh(frm) {
		const page = frm.page;
		const to = __("Bulk Actions");
		let moved = false;

		[__("View Ledger"), __("View Leave Balance")].forEach((label) => {
			const $btn = page.inner_toolbar.children(`button[data-label="${encodeURIComponent(label)}"]`);
			if (!$btn.length) return;
			$btn.css("display", "none");
			frm.add_custom_button(label, () => $btn.trigger("click"), to);
			moved = true;
		});
		if (!moved) return;

		page.get_or_add_inner_group_button(to).prependTo(page.inner_toolbar); // first, as on the other forms

		// small screens: the "..." menu repeats the toolbar's buttons: not the hidden ones
		page.menu.children("li.user-action").each((_, li) => {
			const text = $(li).text().trim();
			if (text === __("View Ledger") || text === __("View Leave Balance")) $(li).remove();
		});
	},
});
