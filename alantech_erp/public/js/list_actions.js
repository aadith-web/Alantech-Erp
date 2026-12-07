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
        $('<a class="alt-actions-item"></a>').text(i.label).on("click", (e) => {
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
					<button type="button" class="btn btn-xs btn-default alt-emp-dots">&#8942;</button>
				</div>`);

      $cell.on("click", ".alt-emp-dots", function (e) {
        e.preventDefault();
        e.stopPropagation();
        window.alt_actions_popup($(this), [
          { label: __("View Details"), action: () => frappe.set_route("Form", lv.doctype, name) },
          ...(frappe.model.can_write(lv.doctype)
            ? [{
              label: __("Edit"),
              action: () => {
                if (frappe.get_meta(lv.doctype)?.allow_rename) {
                  frappe.model.rename_doc(lv.doctype, name, () => lv.refresh());
                } else {
                  frappe.set_route("Form", lv.doctype, name);
                }
              },
            }]
            : []),
        ]);
      });

      $cell.on("click", (e) => e.stopPropagation());
      $row.find(".level-left").first().append($cell);
    });
  }

  $(document).on("click.alt_list_menu", () => $(".alt-emp-menu.show").removeClass("show"));
});