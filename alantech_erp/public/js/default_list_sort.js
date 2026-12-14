// Default list sort: every List View opens newest first (Created On, descending).
//
// Frappe keeps the sort a user last used per DocType (user settings sort_by / sort_order) and
// that saved sort wins over the DocType default. Lists opened before this change therefore kept
// showing "Customer Name" ascending. This file gives each user one reset: the first time a List
// View opens with no sort_version, the saved sort is replaced by creation desc and stamped with
// sort_version. After that the user's own column-header choice is kept.
(function alt_default_list_sort() {
  const SORT_VERSION = 2;
  const DEFAULT_SORT_BY = "creation";
  const DEFAULT_SORT_ORDER = "desc";

  function install() {
    const ListView = frappe.views && frappe.views.ListView;
    if (!ListView || ListView.prototype.__alt_default_sort) return;
    ListView.prototype.__alt_default_sort = true;

    const original_setup_defaults = ListView.prototype.setup_defaults;
    ListView.prototype.setup_defaults = function () {
      try {
        const view = this.view_name || "List";
        this.user_settings = this.user_settings || {};
        const saved = this.user_settings[view] || {};

        // Every list opens newest first: a sort saved from a column header is not reused on refresh
        const wanted = saved.sort_by !== DEFAULT_SORT_BY || saved.sort_order !== DEFAULT_SORT_ORDER;
        if (saved.sort_version !== SORT_VERSION || wanted) {
          const patch = { sort_version: SORT_VERSION, sort_by: DEFAULT_SORT_BY, sort_order: DEFAULT_SORT_ORDER };
          // Update in memory first so setup_defaults below uses the default sort.
          this.user_settings[view] = Object.assign({}, saved, patch);
          if (frappe.model && frappe.model.user_settings) {
            frappe.model.user_settings.save(this.doctype, view, patch);
          }
        }
      } catch (e) {
        // Never block a list from opening because of this default.
        console.warn("default list sort:", e);
      }
      return original_setup_defaults.apply(this, arguments);
    };
  }

  // The desk bundle loads before the List View class is defined in some builds, so try now and
  // again once the app is ready.
  install();
  $(document).on("app_ready", install);
})();
