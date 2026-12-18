// Lead list: the "Search records..." box also finds a Mobile No / WhatsApp, typed in any part of it,
// with or without spaces, hyphens or "+" (+971-50 / 050 / 971501234567 all find the same lead).
// alantech_branding listSearch.js reads these settings: alt_search_fields are searched with "contains";
// a typed phone number is searched without separators in alt_search_digit_fields (Lead.mobile_search,
// a digits-only copy of both numbers filled on save: setup/lead_numbering_and_search.py).
// Loaded through doctype_list_js in hooks.py.

(() => {
	const settings = (frappe.listview_settings["Lead"] = frappe.listview_settings["Lead"] || {});
	settings.alt_search_fields = ["mobile_search"];
	settings.alt_search_digit_fields = ["mobile_search"];
	settings.alt_search_placeholder = __("Search by name, ID, mobile no...");
})();
