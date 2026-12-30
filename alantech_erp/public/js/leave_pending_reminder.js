// Popup for leave requests waiting on the user. Each request is shown once per browser session.
(() => {
  const DT = "Leave Application";
  const esc = (v) => frappe.utils.escape_html(v || "");
  const day = (d) => moment(d).format("DD MMM YYYY");

  function show(rows) {
    // one line per employee
    const groups = new Map();
    rows.forEach((r) => {
      if (!groups.has(r.employee)) groups.set(r.employee, []);
      groups.get(r.employee).push(r);
    });
    const lines = [...groups.values()].slice(0, 3).map((items) => {
      const r = items[0];
      if (items.length > 1) {
        const link = `/desk/leave-application?employee=${encodeURIComponent(r.employee)}&status=Open`;
        return `<li><a href="${link}">${esc(r.employee_name)}</a> (${__("{0} requests", [items.length])})</li>`;
      }
      const dates = r.from_date === r.to_date ? day(r.from_date) : `${day(r.from_date)} - ${day(r.to_date)}`;
      const link = frappe.utils.get_form_link(DT, r.name);
      return `<li><a href="${link}">${esc(r.employee_name)}</a> - ${esc(__(r.leave_type))} - ${dates}</li>`;
    });

    const dialog = frappe.msgprint({
      title: __("Pending Leave Requests ({0})", [rows.length]),
      message: `<p>${__("Please review and take action.")}</p><ul>${lines.join("")}</ul>`,
      primary_action: {
        label: __("View All"),
        action: () => {
          dialog.hide();
          frappe.route_options = { status: "Open", docstatus: 0 };
          frappe.set_route("List", DT);
        },
      },
    });
  }

  const check = () => {
    if (document.hidden) return;
    frappe.xcall("alantech_erp.setup.leave_workflow.get_pending_reminders").then((rows) => {
      const key = `alt_leave_reminded:${frappe.session.user}`;
      let seen = [];
      try {
        seen = JSON.parse(sessionStorage.getItem(key)) || [];
      } catch (e) { }
      const fresh = (rows || []).filter((r) => !seen.includes(r.name));
      if (!fresh.length) return;
      try {
        sessionStorage.setItem(key, JSON.stringify(seen.concat(fresh.map((r) => r.name))));
      } catch (e) { }
      show(fresh);
    });
  };
  $(document).on("app_ready", () => {
    check();
    setInterval(check, 5 * 60 * 1000);
  });
})();