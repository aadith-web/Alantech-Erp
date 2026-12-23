// Sidebar: hide the "Switch to Frappe CRM" banner (ERPNext adds it to frappe.ui.sidebar_banners). Only the CRM
// banner is removed; the other banners stay. Runs when the page loads and on every page change.
(function initAlantechHideCrmBanner() {
	if (window.__alantechHideCrmBanner) return;
	window.__alantechHideCrmBanner = true;

	function prune() {
		const banners = frappe.ui && frappe.ui.sidebar_banners;
		if (!Array.isArray(banners)) return;
		frappe.ui.sidebar_banners = banners.filter((banner) => {
			try {
				const info = typeof banner === "function" ? banner() : banner;
				return !(info && info.app === "crm");
			} catch (e) {
				return true;
			}
		});
	}

	$(function () {
		prune();
		$(document).on("page-change", prune);
	});
})();
