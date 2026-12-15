// Idle session warning: after 15 minutes without mouse, keyboard, touch or scroll activity in the
// desk, a dialog shows a 2-minute countdown. "Stay signed in" keeps the session; if the countdown
// ends (or "Log out" is clicked) the user is logged out and sent to the login page.
// The server's own idle timeout (System Settings > Session Expiry) is separate and longer.
(() => {
	const IDLE_LIMIT_MS = 15 * 60 * 1000;
	const WARNING_SECONDS = 120;
	const CHECK_EVERY_MS = 5000;
	const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "wheel"];

	let last_active = Date.now();
	let dialog = null;
	let countdown = null;

	function on_activity() {
		if (!dialog) last_active = Date.now(); // during the warning only "Stay signed in" counts
	}

	function log_out() {
		stop_countdown();
		if (dialog) dialog.hide();
		frappe.call({
			method: "logout",
			callback: () => {
				window.location.href = "/login";
			},
			error: () => {
				window.location.href = "/login";
			},
		});
	}

	function stay_signed_in() {
		stop_countdown();
		if (dialog) dialog.hide();
		dialog = null;
		last_active = Date.now();
		frappe.call({ method: "ping" }); // refreshes the server-side session
	}

	function stop_countdown() {
		if (countdown) clearInterval(countdown);
		countdown = null;
	}

	function show_warning() {
		let seconds = WARNING_SECONDS;
		dialog = new frappe.ui.Dialog({
			title: __("Are you still there?"),
			static: true,
			fields: [{ fieldtype: "HTML", fieldname: "message" }],
			primary_action_label: __("Stay signed in"),
			primary_action: stay_signed_in,
			secondary_action_label: __("Log out"),
			secondary_action: log_out,
		});
		const message = () =>
			`<p>${__("You have been inactive for 15 minutes. You will be logged out in")} <b>${seconds}</b> ${__("seconds unless you stay signed in.")}</p>`;
		dialog.fields_dict.message.$wrapper.html(message());
		dialog.show();
		countdown = setInterval(() => {
			seconds -= 1;
			if (seconds <= 0) {
				log_out();
				return;
			}
			dialog.fields_dict.message.$wrapper.html(message());
		}, 1000);
	}

	function check() {
		if (dialog || !frappe.session || frappe.session.user === "Guest") return;
		if (Date.now() - last_active >= IDLE_LIMIT_MS) show_warning();
	}

	if (!frappe.session || frappe.session.user === "Guest") return;
	ACTIVITY_EVENTS.forEach((event) => document.addEventListener(event, on_activity, { passive: true }));
	setInterval(check, CHECK_EVERY_MS);
})();
