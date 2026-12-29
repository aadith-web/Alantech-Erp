// List views: clicking a record's ID opens its print preview, in the DocType's default print format.
// The rest of the row still opens the form. Applies to every DocType the user may print.
(function () {
  // the record's ID shown as text: the ID column, or the ID line under the title
  function is_id(el, name) {
    const filter = el.getAttribute("data-filter") || "";
    return (
      el.textContent.trim() === name ||
      el.getAttribute("title") === name ||
      filter === `name,=,${name}` ||
      filter === `name,=,${encodeURIComponent(name)}`
    );
  }

  function on_click(e) {
    if (e.button !== 0 || !e.target.closest) return;
    const row = e.target.closest(".list-row");
    if (!row || e.target.closest("input, button, .list-row-head")) return;

    const view = window.cur_list;
    if (!view || !view.doctype || !frappe.model.can_print(view.doctype)) return;
    if (!view.$result || !view.$result[0].contains(row)) return;

    const checkbox = row.querySelector(".list-row-checkbox");
    const name = checkbox && checkbox.getAttribute("data-name");
    if (!name) return;
    // the checkbox may hold the name URL-escaped
    let plain = name;
    try {
      plain = decodeURIComponent(name);
    } catch (err) {
      // a literal % in the name
    }

    let el = e.target;
    while (el && el !== row && !is_id(el, plain)) el = el.parentElement;
    if (!el || el === row) return;

    // before the row (opens the form) and the ID column (filters the list) see the click
    e.preventDefault();
    e.stopImmediatePropagation();

    if (e.ctrlKey || e.metaKey) {
      window.open(`/desk/print/${encodeURIComponent(view.doctype)}/${encodeURIComponent(plain)}`);
    } else {
      frappe.set_route("print", view.doctype, plain);
    }
  }

  document.addEventListener("click", on_click, true);
})();