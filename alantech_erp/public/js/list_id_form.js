// List views: clicking a record's ID opens its form, like the rest of the row. Frappe filters the list by the
// value instead. (It opened the print preview for a while: Print is on the form.)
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
    if (!view || !view.doctype) return;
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
      window.open(frappe.utils.get_form_link(view.doctype, plain));
    } else {
      frappe.set_route("Form", view.doctype, plain);
    }
  }

  document.addEventListener("click", on_click, true);
})();