// Actions column (three-dot menu with "View Details") on all List Views.
// Employee has its own, richer menu in employee_list.js, so it is skipped here.
// Floating actions popup, attached to <body> so the list never clips it.
// Its styles are added here (not in a .css file): without position: fixed the popup lands at
// the bottom of the page, out of sight.
(function alt_actions_popup_style() {
  if (document.getElementById("alt-actions-popup-style")) return;
  const style = document.createElement("style");
  style.id = "alt-actions-popup-style";
  style.textContent = `
.alt-actions-popup {
  position: fixed; z-index: 1060; margin: 0; padding: 4px; list-style: none; min-width: 180px;
  background: var(--fg-color, #fff); border: 1px solid var(--border-color, #e2e2e2);
  border-radius: var(--border-radius-md, 8px); box-shadow: var(--shadow-lg, 0 8px 24px rgba(0,0,0,.12));
}
.alt-actions-popup .alt-actions-item {
  display: block; padding: 6px 10px; border-radius: var(--border-radius-sm, 6px);
  color: var(--text-color, #1f272e); font-size: var(--text-sm, 13px); white-space: nowrap;
  cursor: pointer; text-decoration: none;
}
.alt-actions-popup .alt-actions-item:hover { background: var(--fg-hover-color, #f3f3f3); text-decoration: none; }
/* Delete in a row menu: red, also on hover (the menu skin in alantech_page_chrome.css sets one colour for all items) */
html body .es-menu .es-menu__item.alt-row-delete.alt-row-delete,
html body .alt-actions-popup .alt-actions-item.alt-row-delete { color: var(--ink-red-6, #cc2929) !important; }
`;
  document.head.appendChild(style);
})();

window.alt_actions_popup = function ($btn, items) {
  const same = $btn.data("alt-open");
  $(".alt-actions-popup").remove();
  $(".alt-emp-dots").data("alt-open", false);
  if (same) return;

  const $p = $('<ul class="alt-actions-popup"></ul>');
  items.forEach((i) => {
    $("<li>")
      .append(
        $('<a class="alt-actions-item"></a>').addClass(i.css_class || "").text(i.label).on("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          $p.remove();
          $btn.data("alt-open", false);
          i.action();
        })
      )
      .appendTo($p);
  });
  $("body").append($p);

  const r = $btn[0].getBoundingClientRect();
  const w = $p.outerWidth(), h = $p.outerHeight();
  let top = r.bottom + 4;
  if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 4);
  const left = Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8));
  $p.css({ top, left });
  $btn.data("alt-open", true);
};

// Row "⋮" menu in the same design as the page "..." menu: Frappe v16's frappe.ui.Dropdown, an
// .es-menu card with section headings, dividers and keyboard navigation (skinned in
// alantech_branding's alantech_page_chrome.css). get_items() runs on every open and returns
// [{ label, action, group?, icon?, theme?, css_class? }]; items in a row with the same `group` form one
// section under that heading, items without one form an unlabeled section.
// On a Frappe without frappe.ui.Dropdown it falls back to alt_actions_popup above.
window.alt_row_menu = function (btn, get_items) {
  const $btn = $(btn);
  if (frappe.ui && frappe.ui.Dropdown) {
    new frappe.ui.Dropdown({
      trigger: $btn,
      align: "end",
      empty_text: __("No actions"),
      options: () => {
        const sections = [];
        (get_items() || []).forEach((i) => {
          const group = i.group || "";
          let s = sections[sections.length - 1];
          if (!s || s.group !== group) {
            s = { group, hide_label: !group, options: [] };
            sections.push(s);
          }
          s.options.push({ label: i.label, icon: i.icon, theme: i.theme, css_class: i.css_class, onclick: () => i.action() });
        });
        return sections;
      },
    });
    // a click on the row opens its form: keep the trigger's click out of it
    $btn.on("click", (e) => e.stopPropagation());
    return;
  }
  $btn.on("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    window.alt_actions_popup($btn, get_items());
  });
};

// "Delete" item of a row's menu, for that row only (also used by employee_list.js). Returns [] when
// the user may not delete: same rule as Delete in the list's bulk Actions menu (ListView
// get_actions_menu_items). Confirming runs Frappe's own bulk delete with this one name, so permission and
// link checks and error messages are the same. Rows ticked for a bulk action stay ticked.
window.alt_row_delete_items = function (lv, docname) {
  const doctype = lv.doctype;
  const name = String(docname);
  if (!frappe.model.can_delete(doctype)) return [];
  if (frappe.model.has_workflow(doctype) && !lv.list_view_settings?.allow_edit) return [];

  const after_delete = () => {
    lv.checked_docnames?.delete(docname);
    lv.checked_docnames?.delete(name);
    lv.last_args = null; // refresh() skips a request repeated within 3 seconds: always reload here
    lv.refresh().then(() => lv.on_row_checked());
  };
  return [{
    label: __("Delete"),
    theme: "red",
    css_class: "alt-row-delete",
    action: () =>
      // same dialog as the bulk Delete: red dot, Cancel and a red Delete button
      frappe.warn(
        __("Confirm"),
        __("Are you sure you want to delete this record?"),
        () => new frappe.ui.BulkOperations({ doctype }).delete([name], after_delete),
        __("Delete")
      ),
  }];
};

$(document).on("click.alt_popup keydown.alt_popup scroll.alt_popup", (e) => {
  if (e.type === "keydown" && e.key !== "Escape") return;
  $(".alt-actions-popup").remove();
  $(".alt-emp-dots").data("alt-open", false);
});
$(window).on("resize.alt_popup", () => $(".alt-actions-popup").remove());
$(document).on("app_ready", () => {
  const EXCLUDE = ["Employee"];
  const proto = frappe.views.ListView.prototype;
  const orig_render = proto.render;

  proto.render = function () {
    const r = orig_render.apply(this, arguments);
    try {
      alt_add_view_details(this);
    } catch (e) {
      console.error("Actions column:", e);
    }
    return r;
  };

  // Per-doctype changes to a row's menu: window.alt_list_row_hooks[doctype](items, { lv, name, row })
  // returns the items to show (e.g. ess_appraisal.js: Submit Self Appraisal in the ESS portal).
  function alt_row_items(lv, name, items) {
    const hook = (window.alt_list_row_hooks || {})[lv.doctype];
    if (!hook) return items;
    const row = (lv.data || []).find((d) => d.name === name) || {};
    return hook(items, { lv, name, row }) || items;
  }

  function alt_add_view_details(lv) {
    if (lv.view !== "List" || EXCLUDE.includes(lv.doctype)) return;

    const $head = lv.$result.find(".list-row-head .level-left").first();
    if ($head.length && !$head.find(".alt-emp-actions-head").length) {
      $head.append(`<div class="list-row-col alt-emp-actions-head">${__("Actions")}</div>`);
    }

    lv.$result.find(".list-row").not(".list-row-head").each(function () {
      const $row = $(this);
      if ($row.find(".alt-emp-actions").length) return;
      const name = $row.find(".list-row-checkbox").data("name");
      if (!name) return;

      const $cell = $(`
				<div class="list-row-col alt-emp-actions">
					<button type="button" class="btn btn-xs btn-default alt-emp-dots" aria-label="${__("Actions")}"><svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg></button>
				</div>`);

      window.alt_row_menu($cell.find(".alt-emp-dots"), () => alt_row_items(lv, name, [
        { label: __("View Details"), action: () => frappe.set_route("Form", lv.doctype, name) },
        ...(frappe.model.can_write(lv.doctype)
          // the form, also where the record can be renamed (rename is on the form's sidebar)
          ? [{ label: __("Edit"), action: () => frappe.set_route("Form", lv.doctype, name) }]
          : []),
        ...window.alt_row_delete_items(lv, name),
      ]));

      $cell.on("click", (e) => e.stopPropagation());
      $row.find(".level-left").first().append($cell);
    });
  }

  $(document).on("click.alt_list_menu", () => $(".alt-emp-menu.show").removeClass("show"));
});
// Print column, just before Actions, on every List View whose DocType has a print format.
// The button opens the print page of that record. "Standard" alone does not count, so lists
// without a print format get no column.
// Print permission, role-restricted formats and the draft / cancelled Print Settings are respected.
$(document).on("app_ready", () => {
  const WIDTH = 60;
  const ICON = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><path d="M6 14h12v8H6z"/></svg>`;

  const style = document.createElement("style");
  style.textContent = `html body .frappe-list .list-row-col.alt-print-col {
  flex: 0 0 ${WIDTH}px; width: ${WIDTH}px; display: flex; justify-content: center; }
html body .page-container .frappe-list .alt-print-col .alt-print-btn {
  display: inline-flex; align-items: center; justify-content: center;
  width: 30px; height: 30px; min-height: 0; padding: 0 !important; border-radius: 7px; }
html body .page-container .frappe-list .alt-print-col .alt-print-btn svg {
  flex: none; width: 17px !important; height: 17px !important; margin: 0; }`;
  document.head.appendChild(style);

  function print_formats(doctype) {
    if (!frappe.model.can_print(doctype)) return [];
    return frappe.meta.get_print_formats(doctype).filter((f) => f !== "Standard");
  }

  // the same page as Print on the form; it selects the print format itself
  function open_print(doctype, name) {
    frappe.set_route("print", doctype, String(name));
  }

  // Actions is pinned to the right on some lists: pin Print beside it, or it scrolls underneath
  function pin($cell, $actions) {
    if (!$actions.length) return;
    const css = getComputedStyle($actions[0]);
    if (css.position !== "sticky") return;
    $cell.css({
      position: "sticky",
      right: (parseFloat(css.right) || 0) + $actions.outerWidth(),
      zIndex: css.zIndex,
      background: "inherit",
    });
  }

  // before the Actions cell when there is one, else last
  function place($row, $cell, actions_class) {
    const $actions = $row.children(actions_class);
    if ($actions.length) {
      if ($cell.next()[0] !== $actions[0]) $actions.before($cell);
    } else if (!$cell.parent().length) {
      $row.append($cell);
    }
    pin($cell, $actions);
  }

  function add_print_column(lv) {
    if (lv.view !== "List" || !lv.$result) return;
    const formats = print_formats(lv.doctype);
    if (!formats.length) return;

    const $head = lv.$result.find(".list-row-head .level-left:not(.checkbox-actions)").first();
    if ($head.length) {
      let $cell = $head.children(".alt-print-col");
      if (!$cell.length) $cell = $(`<div class="list-row-col alt-print-col">${__("Print")}</div>`);
      place($head, $cell, ".alt-emp-actions-head");
    }

    lv.$result.find(".list-row").not(".list-row-head").each(function () {
      const $row = $(this);
      const $left = $row.find(".level-left").first();
      let $cell = $left.children(".alt-print-col");
      if (!$cell.length) {
        const name = $row.find(".list-row-checkbox").data("name");
        if (!name) return;
        const doc = (lv.data || []).find((d) => d.name === String(name)) || {};

        $cell = $(`<div class="list-row-col alt-print-col"></div>`);
        // a click here must not open the form
        $cell.on("click", (e) => e.stopPropagation());

        if (frappe.model.can_print_docstatus(lv.doctype, doc.docstatus || 0)) {
          const $btn = $(`<button type="button" class="btn btn-xs btn-default alt-print-btn"
            title="${__("Print")}" aria-label="${__("Print")}">${ICON}</button>`).appendTo($cell);
          $btn.on("click", () => open_print(lv.doctype, name));
        }
      }
      place($left, $cell, ".alt-emp-actions");
    });
  }

  // Print page: its back arrow is Frappe's phone-only button, which has no click handler on a desktop
  // (mobile_nav.js binds it on small screens, and defines frappe.ui.MobileNav when it does)
  $(document).on("click", ".page-head .page-back-button", () => {
    const [view, doctype] = frappe.get_route();
    if (view !== "print" || frappe.ui.MobileNav) return;
    if (window.alt_can_go_back ? window.alt_can_go_back() : frappe.get_prev_route().length) {
      window.history.back();
    } else {
      frappe.set_route("List", doctype);
    }
  });

  const proto = frappe.views.ListView.prototype;
  const orig_render = proto.render;
  proto.render = function () {
    const r = orig_render.apply(this, arguments);
    // after the Actions column: Employee adds its own from listview_settings.refresh
    setTimeout(() => {
      try {
        add_print_column(this);
      } catch (e) {
        console.error("Print column:", e);
      }
    });
    return r;
  };
});