// Bell beside the user's name and role in the header: unread dot, and a dialog with the latest 10
// notifications. Clicking one marks it read and opens its record; View All opens the full
// Notification Log list. The bell only shows the user's own notifications (setup/notifications.py,
// and setup/notification_routing.py decides which module's notifications reach a user).
// The /desk home page has its own header and bell (alantech_branding AppLauncher.vue): it opens this
// same dialog through window.alantech_open_notifications and follows "alantech-unread-count".
(function initAlantechNotificationBell() {
	if (window.__alantechNotificationBell) return;
	window.__alantechNotificationBell = true;

	const LATEST = 10;

	// "08-12-2026, 10:30 AM": the system date format, 12-hour time, in the user's time zone
	function sent_on(creation) {
		if (!creation) return "";
		const when = frappe.datetime.convert_to_user_tz(creation, false);
		const date_format = frappe.datetime.get_user_date_fmt().toUpperCase();
		return `${when.format(date_format)}, ${when.format("hh:mm A")}`;
	}
	const BELL_SVG =
		'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
		'<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"></path><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path></svg>';

	function set_unread(count) {
		const n = Math.max(0, Number(count) || 0);
		const $dot = $(".alt-bell-dot");
		$dot.toggleClass("hidden", n === 0).text(n > 99 ? "99+" : n);
		$(".alt-bell").attr("aria-label", n ? __("Notifications") + ` (${n})` : __("Notifications"));
		window.dispatchEvent(new CustomEvent("alantech-unread-count", { detail: n }));
	}

	function refresh_unread() {
		return frappe.xcall("alantech_erp.setup.notifications.get_unread_count").then(set_unread).catch(() => {});
	}

	function build() {
		if ($(".alt-bell").length) return;
		const $right = $(".at-ph__right");
		const $user = $right.find(".at-ph__user");
		if (!$right.length || !$user.length) return;
		$(
			'<button type="button" class="alt-bell" aria-haspopup="dialog">' +
				BELL_SVG +
				'<span class="alt-bell-dot hidden" aria-live="polite"></span></button>'
		)
			.insertBefore($user)
			.on("click", open_dialog);
		set_unread(frappe.boot.notification_unread_count || 0);
		refresh_unread();
	}

	function open_record(log) {
		if (log.document_type && log.document_name) {
			frappe.set_route("Form", log.document_type, log.document_name);
		} else if (log.link) {
			frappe.set_route(String(log.link).replace(/^\/app\//, ""));
		}
	}

	function render_items(logs) {
		if (!logs.length) {
			return `<p class="text-muted alt-bell-empty">${__("No new notifications.")}</p>`;
		}
		return `<ul class="alt-bell-list">${logs
			.map(
				(log) => `
				<li>
					<a href="#" class="alt-bell-item ${log.read ? "" : "unread"}" data-name="${frappe.utils.escape_html(log.name)}">
						<span class="alt-bell-subject">${log.subject || ""}</span>
						<span class="alt-bell-time text-muted" title="${frappe.utils.escape_html(frappe.datetime.prettyDate(log.creation))}">${frappe.utils.escape_html(sent_on(log.creation))}</span>
					</a>
				</li>`
			)
			.join("")}</ul>`;
	}

	function open_dialog() {
		const dialog = new frappe.ui.Dialog({
			title: __("Notifications"),
			fields: [{ fieldname: "list", fieldtype: "HTML" }],
			primary_action_label: __("View All"),
			primary_action() {
				dialog.hide();
				frappe.set_route("List", "Notification Log");
			},
			secondary_action_label: __("Clear all"),
			// marks every unread notification of the user as read; the popup empties, rows stay in Notification Log
			secondary_action() {
				frappe
					.xcall("alantech_erp.setup.notifications.mark_all_read")
					.then((r) => {
						set_unread(r && r.unread);
						$body.html(render_items([]));
					})
					.catch(() => {});
			},
		});
		const $body = dialog.get_field("list").$wrapper;
		$body.html(`<p class="text-muted">${__("Loading")}…</p>`);
		dialog.show();

		frappe
			.xcall("alantech_erp.setup.notifications.get_notification_logs", { limit: LATEST })
			.then((result) => {
				const logs = ((result && result.notification_logs) || []).filter((log) => !log.read);
				$body.html(render_items(logs));
				$body.on("click", ".alt-bell-item", function (e) {
					e.preventDefault();
					const name = $(this).attr("data-name");
					const log = logs.find((l) => l.name === name);
					$(this).removeClass("unread");
					dialog.hide();
					frappe
						.xcall("alantech_erp.setup.notifications.mark_read", { names: [name] })
						.then((r) => set_unread(r && r.unread))
						.catch(() => {});
					if (log) open_record(log);
				});
			})
			.catch(() => $body.html(`<p class="text-muted">${__("Could not load notifications.")}</p>`));
	}

	window.alantech_open_notifications = open_dialog;

	$(document).ready(() => {
		build();
		let queued = false; // once per frame, however much changed
		new MutationObserver(() => {
			if (queued) return;
			queued = true;
			requestAnimationFrame(() => {
				queued = false;
				build();
			});
		}).observe(document.body, { childList: true, subtree: true });
	});
	frappe.realtime?.on("notification", refresh_unread);
	frappe.realtime?.on("alt_notification_read", (data) => set_unread(data && data.unread));
})();
