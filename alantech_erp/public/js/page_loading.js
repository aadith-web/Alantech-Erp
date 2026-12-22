// Loading indicator for pages and views. While a request is pending, a thin bar runs at the top of
// the desk. A request started by a click (opening a list, form, report, or a button) also dims the
// page and blocks clicks until it is answered, so repeated clicks do not send duplicate requests.
// Background calls (polling, reminders) only show the top bar, never the block.
(function initAlantechPageLoading() {
	if (window.__alantechPageLoading) return;
	window.__alantechPageLoading = true;

	const SHOW_DELAY = 250; // quick answers show nothing
	const CLICK_WINDOW = 1500; // ms after a click: the request counts as user-started
	const MAX_WAIT = 20000; // a request that never answers releases the page after this

	const active = new Map(); // jqXHR -> true when started by a click
	let lastClick = 0;
	let timer = null;
	let safety = null;
	let bar = null;
	let overlay = null;

	function ensureElements() {
		if (bar) return;
		bar = $('<div class="alt-page-loading-bar" aria-hidden="true"></div>').appendTo("body");
		overlay = $(
			'<div class="alt-page-loading" aria-hidden="true"><div class="alt-page-loading-card">' +
				'<img src="/assets/alantech_erp/images/alantech-logo.png" alt="">' +
				'<div class="alt-page-loading-spinner"></div></div></div>'
		).appendTo("body");
	}

	function update() {
		ensureElements();
		const any = active.size > 0;
		const blocking = [...active.values()].some(Boolean);
		bar.toggleClass("show", any);
		overlay.toggleClass("show", blocking);
		clearTimeout(safety);
		safety = null;
		if (any) safety = setTimeout(() => { active.clear(); update(); }, MAX_WAIT);
	}

	function schedule() {
		if (timer) return;
		timer = setTimeout(() => {
			timer = null;
			update();
		}, SHOW_DELAY);
	}

	document.addEventListener("click", () => { lastClick = Date.now(); }, true);

	$(document).on("ajaxSend", (e, xhr) => {
		active.set(xhr, Date.now() - lastClick < CLICK_WINDOW);
		schedule();
	});
	$(document).on("ajaxComplete", (e, xhr) => {
		active.delete(xhr);
		if (active.size === 0) {
			clearTimeout(timer);
			timer = null;
		}
		update();
	});
})();
