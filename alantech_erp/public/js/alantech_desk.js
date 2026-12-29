// Login always lands on /desk: drop the saved last-visited route and ?redirect-to
// before Frappe's login handler reads them.
(() => {
	if (!location.pathname.startsWith("/login")) return;
	try { localStorage.removeItem("last_visited"); } catch (e) { }
	const url = new URL(location.href);
	if (url.searchParams.has("redirect-to")) {
		url.searchParams.delete("redirect-to");
		history.replaceState(null, "", url.pathname + url.search + url.hash);
	}
})();
// Alantech ERP — apps screen (/desk) welcome banner for Frappe v16.
// Adds a greeting hero above the app icons. Pure decoration: if the v16 markup
// changes and .desktop-container is not found, nothing happens.
(() => {
	const HERO_CLASS = "al-desk-hero";

	function greeting() {
		const h = new Date().getHours();
		if (h < 12) return __("Good morning");
		if (h < 17) return __("Good afternoon");
		return __("Good evening");
	}

	function first_name() {
		const info = frappe.user_info ? frappe.user_info(frappe.session.user) : null;
		const full = (info && info.fullname) || frappe.boot?.user?.first_name || frappe.session.user;
		return String(full).split(" ")[0];
	}

	function build_hero() {
		// "Tuesday, 08/12/2026": the weekday, then the date in the site's date format
		const weekday = new Date().toLocaleDateString(frappe.boot?.lang || undefined, { weekday: "long" });
		const date = `${weekday}, ${frappe.datetime.str_to_user(frappe.datetime.get_today())}`;
		const esc = frappe.utils.escape_html;
		return $(`
			<section class="${HERO_CLASS}" aria-label="${esc(__("Welcome"))}">
				<div class="al-desk-hero__text">
					<p class="al-desk-hero__date">${esc(date)}</p>
					<h1 class="al-desk-hero__title">${esc(greeting())}, ${esc(first_name())}</h1>
					<p class="al-desk-hero__subtitle">${esc(__("Pick an app to get started."))}</p>
				</div>
			</section>
		`);
	}

	function ensure_hero() {
		const $container = $(".desktop-wrapper .desktop-container");
		if (!$container.length) return;
		const $existing = $container.children("." + HERO_CLASS);
		if ($existing.length) {
			// refresh greeting/date when the page is shown again later in the day
			$existing.replaceWith(build_hero());
		} else {
			$container.prepend(build_hero());
		}
		$container.addClass("al-desk-launcher");
	}

	// The desktop page re-renders its icons on every show; re-attach after it does.
	let observer = null;
	function watch() {
		const el = document.querySelector(".desktop-wrapper .desktop-container");
		if (!el || el.dataset.alWatched) return;
		el.dataset.alWatched = "1";
		observer = new MutationObserver(() => {
			if (!el.querySelector(":scope > ." + HERO_CLASS)) ensure_hero();
		});
		observer.observe(el, { childList: true });
	}

	function on_route() {
		if (frappe.get_route_str?.() !== "desktop" && !document.querySelector(".desktop-wrapper")) return;
		// wait a tick for the page body to be rendered
		setTimeout(() => {
			ensure_hero();
			watch();
		}, 0);
	}

	$(document).on("page-change", on_route);
	frappe.router?.on?.("change", on_route);
	$(on_route);
})();

// Login page: a blocked employee (Inactive / Left, right password) sees "Please contact Administrator."
// instead of Frappe's "invalid credentials" (api/auth.get_login_error_message). Runs only after a failed
// login; any other failure keeps Frappe's message.
(() => {
	if (!location.pathname.startsWith("/login") || !window.jQuery) return;

	let checking = false;

	function show_message(msg) {
		const root = document.querySelector(".page-card") || document.body;
		const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
		let node;
		while ((node = walker.nextNode())) {
			if (/^\s*invalid\b/i.test(node.nodeValue)) {
				node.nodeValue = msg;
				return;
			}
		}
		if (window.login && typeof window.login.set_status === "function") {
			window.login.set_status(msg, "red");
		}
	}

	window.jQuery(document).ajaxComplete((event, xhr, settings) => {
		if (checking || xhr.status !== 401 || typeof settings.data !== "string") return;
		const params = new URLSearchParams(settings.data);
		if (params.get("cmd") !== "login" && !String(settings.url).includes("/api/method/login")) return;
		const usr = params.get("usr");
		const pwd = params.get("pwd");
		if (!usr || !pwd) return;

		checking = true;
		frappe.call({
			method: "alantech_erp.api.auth.get_login_error_message",
			type: "POST",
			args: { usr, pwd },
			freeze: false,
			silent: true,
			callback: (r) => {
				if (r && r.message) show_message(r.message);
			},
			error: () => { },
			always: () => { checking = false; },
		});
	});
})();

// Login page: the desk loading indicator (public/js/page_loading.js, same markup and look) is shown
// while the login request runs and stays up after a successful login until /desk opens. Frappe's
// success handler replaces the whole page body with a bare splash, which showed as a blank screen.
// A watcher on <body> puts the indicator back whenever the body is replaced, so it does not depend
// on jQuery's ajaxComplete (it does not run once Frappe has swapped the page). A failed login hides it.
(() => {
	if (!location.pathname.startsWith("/login")) return;

	const MARKUP =
		'<div class="alt-page-loading-card">' +
		'<img src="/assets/alantech_erp/images/alantech-logo.png" alt="">' +
		'<div class="alt-page-loading-spinner"></div></div>';

	let active = false;
	let overlay = null;

	function attach() {
		if (!overlay) {
			overlay = document.createElement("div");
			overlay.className = "alt-page-loading";
			overlay.setAttribute("aria-hidden", "true");
			overlay.innerHTML = MARKUP;
		}
		if (!overlay.isConnected) document.body.appendChild(overlay);
		overlay.classList.add("show");
		document.body.classList.add("alt-login-loading");
	}

	function show() {
		active = true;
		attach();
	}

	function hide() {
		active = false;
		if (overlay) overlay.classList.remove("show");
		document.body.classList.remove("alt-login-loading");
	}

	function is_login_request(settings) {
		if (String(settings.url || "").includes("/api/method/login")) return true;
		return typeof settings.data === "string" && new URLSearchParams(settings.data).get("cmd") === "login";
	}

	function start_watch() {
		// Frappe's success handler sets body.innerHTML to its splash: show the indicator over it
		new MutationObserver(() => {
			if (document.body.querySelector(":scope > .splash")) active = true;
			if (active && (!overlay || !overlay.isConnected)) attach();
		}).observe(document.body, { childList: true });
	}

	if (document.body) start_watch();
	else document.addEventListener("DOMContentLoaded", start_watch);

	if (window.jQuery) {
		const $ = window.jQuery;
		$(document).on("ajaxSend", (e, xhr, settings) => {
			if (is_login_request(settings)) show();
		});
		$(document).on("ajaxComplete", (e, xhr, settings) => {
			if (!is_login_request(settings)) return;
			const msg = xhr.responseJSON && xhr.responseJSON.message;
			if (xhr.status === 200 && (msg === "Logged In" || msg === "No App")) show();
			else hide();
		});
	}

	// back button from the desk restores this page from cache: no stuck indicator
	window.addEventListener("pageshow", (e) => { if (e.persisted) hide(); });
})();
