// Notification Log list: "Clear all" marks every unread notification of the user as read (the same as the
// bell's Clear all). Rows are kept; nothing is deleted. Server: setup/notifications.mark_all_read.
frappe.listview_settings["Notification Log"] = Object.assign(frappe.listview_settings["Notification Log"] || {}, {
	onload(lv) {
		lv.page.add_inner_button(__("Clear all"), () => {
			frappe
				.xcall("alantech_erp.setup.notifications.mark_all_read")
				.then(() => {
					frappe.show_alert({ message: __("All notifications marked as read"), indicator: "green" });
					lv.refresh();
				})
				.catch(() => {});
		});
	},
});
