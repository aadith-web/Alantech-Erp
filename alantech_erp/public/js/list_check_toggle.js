// HRMS list views: every Check column (Enabled, Disabled, Is Active, ...) is a working on/off switch.
//
// Frappe draws a Check value in a list row as a *disabled* checkbox inside an <a class="filterable">,
// and the list design (alantech_branding alantech_table.css) gives it `pointer-events: none` so it
// looks like a switch. A click therefore went to the filter link and added "?enabled=1" to the URL
// instead of changing the record. Here the checkbox is drawn enabled, outside the filter link, and a
// click saves the new value with frappe.client.set_value: the document is saved, so its validations
// and the server's permission checks still run. If the save fails, the switch goes back.
//
// Scope: lists of the HR sidebars, the same set as setup/hr_access.py (every sidebar shipped by
// hrms, "HR & Payroll", "Employee Self Service"), plus doctypes of the HR and Payroll modules.
// Left as they were (a click would not stick or is not allowed at all):
//   - a list's own formatter for the field (Loan Rule, Gratuity Rule draw their own switch)
//   - read-only, virtual and fetched fields (the value is computed and a save would overwrite it)
//   - submitted / cancelled rows, unless the field is "Allow on Submit"
// Loaded through the desk bundle (scripts/build_desk_bundle.sh).
(function alt_list_check_toggle() {
  const TOGGLE = "alt-list-toggle";
  const HR_SIDEBAR_NAMES = ["HR & Payroll", "Employee Self Service"];
  const HR_MODULES = ["HR", "Payroll"];

  // The list design blocks clicks on row checkboxes; switches drawn here take them again.
  // Same selector as alantech_table.css plus the toggle class, so it wins without !important.
  if (!document.getElementById("alt-list-toggle-style")) {
    const style = document.createElement("style");
    style.id = "alt-list-toggle-style";
    style.textContent = `
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).${TOGGLE} {
  pointer-events: auto;
  cursor: pointer;
  transition: background-color .15s, background-position .15s;
}
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).${TOGGLE}:focus-visible {
  outline: 2px solid var(--at-primary, #2490ef);
  outline-offset: 2px;
}
html body .page-container .frappe-list .list-row-col:not(.list-subject, .select-like) input[type="checkbox"]:not(.list-row-checkbox).${TOGGLE}.is-busy {
  pointer-events: none;
  cursor: progress;
  opacity: .6;
}`;
    document.head.appendChild(style);
  }

  // doctypes linked from an HR sidebar, built once from the boot payload
  let hr_doctypes = null;
  function get_hr_doctypes() {
    if (hr_doctypes) return hr_doctypes;
    hr_doctypes = new Set();
    const sidebars = (frappe.boot && frappe.boot.module_sidebars) || {};
    const walk = (items) =>
      (items || []).forEach((item) => {
        if (!item) return;
        if (item.link_to && (!item.link_type || item.link_type === "DocType")) hr_doctypes.add(item.link_to);
        walk(item.items || item.child_items || item.children);
      });
    Object.values(sidebars).forEach((sb) => {
      if (sb && (sb.app === "hrms" || HR_SIDEBAR_NAMES.includes(sb.name))) walk(sb.items);
    });
    return hr_doctypes;
  }

  function is_hr_list(doctype) {
    if (!doctype) return false;
    if (get_hr_doctypes().has(doctype)) return true;
    const meta = frappe.get_meta(doctype);
    return !!(meta && HR_MODULES.includes(meta.module));
  }

  function can_toggle(list, df, doc) {
    if (!df || df.fieldtype !== "Check") return false;
    if (df.read_only || df.is_virtual || df.fetch_from) return false;
    if (cint(doc.docstatus) === 2) return false;
    if (cint(doc.docstatus) === 1 && !df.allow_on_submit) return false;
    if (list.settings && list.settings.formatters && list.settings.formatters[df.fieldname]) return false;
    return true;
  }

  function title_for(df, on) {
    const label = __(df.label || df.fieldname);
    return on ? __("{0}: Yes. Click to turn off", [label]) : __("{0}: No. Click to turn on", [label]);
  }

  // Turns the cell Frappe drew into a switch: enabled checkbox, no filter link around it.
  function to_toggle(html, df, doc, doctype) {
    const tpl = document.createElement("template");
    tpl.innerHTML = html;
    const box = tpl.content.querySelector('input[type="checkbox"]');
    if (!box) return html;
    const on = !!cint(doc[df.fieldname]);
    const link = box.closest("a.filterable");
    if (link) {
      const span = document.createElement("span");
      span.className = link.className.replace(/\bfilterable\b/, "").trim();
      while (link.firstChild) span.appendChild(link.firstChild);
      link.replaceWith(span);
    }
    box.removeAttribute("disabled");
    box.className = TOGGLE;
    if (on) box.setAttribute("checked", "");
    box.setAttribute("role", "switch");
    box.setAttribute("aria-checked", on ? "true" : "false");
    box.setAttribute("aria-label", __(df.label || df.fieldname));
    box.setAttribute("title", title_for(df, on));
    box.dataset.doctype = doctype;
    box.dataset.name = doc.name;
    box.dataset.fieldname = df.fieldname;
    // the cell's hover title ("Enabled: 1") would hide the switch's own
    const cell = box.parentElement && box.parentElement.closest("[title]");
    if (cell) cell.removeAttribute("title");
    return tpl.innerHTML;
  }

  function install() {
    const ListView = frappe.views && frappe.views.ListView;
    if (!ListView || ListView.prototype.__alt_list_check_toggle) return;
    ListView.prototype.__alt_list_check_toggle = true;

    const original = ListView.prototype.get_column_html;
    ListView.prototype.get_column_html = function (col, doc, show_in_mobile) {
      const html = original.apply(this, arguments);
      try {
        if (!col || col.type !== "Field" || this.view_name !== "List") return html;
        if (!can_toggle(this, col.df, doc) || !is_hr_list(this.doctype)) return html;
        return to_toggle(html, col.df, doc, this.doctype);
      } catch (e) {
        console.warn("list check toggle:", e);
        return html;
      }
    };
  }

  function list_for(doctype) {
    const list = window.cur_list;
    return list && list.doctype === doctype ? list : null;
  }

  // Delegated on the document, so it works for every list without hooking each one.
  // click: keep the row from opening the form (Frappe's row handler already skips checkboxes).
  $(document).on("click", `.frappe-list input.${TOGGLE}`, (e) => e.stopPropagation());

  $(document).on("change", `.frappe-list input.${TOGGLE}`, (e) => {
    const box = e.currentTarget;
    const { doctype, name, fieldname } = box.dataset;
    const value = box.checked ? 1 : 0;
    const df = frappe.meta.get_docfield(doctype, fieldname) || { label: fieldname, fieldname };
    const set_state = (on) => {
      box.checked = !!on;
      box.setAttribute("aria-checked", on ? "true" : "false");
      box.setAttribute("title", title_for(df, on));
    };

    set_state(value);
    box.classList.add("is-busy");
    frappe
      .xcall("frappe.client.set_value", { doctype, name, fieldname, value })
      .then(() => {
        const list = list_for(doctype);
        const row = list && (list.data || []).find((d) => d.name === name);
        if (row) row[fieldname] = value;
        frappe.show_alert(
          {
            message: __("{0} {1}: {2} turned {3}", [
              __(doctype),
              frappe.utils.escape_html(name).bold(),
              __(df.label || fieldname),
              value ? __("on") : __("off"),
            ]),
            indicator: "green",
          },
          3
        );
        // the Status column and indicators often follow the field: redraw the rows
        if (list) list.refresh();
      })
      .catch(() => {
        // validation or permission error (Frappe shows its message): put the switch back
        set_state(!value);
      })
      .finally(() => box.classList.remove("is-busy"));
  });

  // The List View class is defined by list.bundle.js, which may load after this file.
  install();
  $(document).on("app_ready", install);
  $(document).on("page-change", install);
  if (frappe.router && frappe.router.on) frappe.router.on("change", install);
})();
