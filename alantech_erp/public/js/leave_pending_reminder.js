// Popup for leave requests waiting on the user. Each is shown once per browser session.
(() => {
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
      const lines = fresh.map((r) => {
        const text = __("Leave request from {0} is pending. Please take the necessary action.", [
          frappe.utils.escape_html(r.employee_name),
        ]);
        const link = frappe.utils.get_form_link("Leave Application", r.name);
        return `<p><a href="${link}">${text}</a></p>`;
      });
      frappe.msgprint({ title: __("Pending Leave Requests"), message: lines.join("") });
    });
  };
  $(document).on("app_ready", () => {
    check();
    setInterval(check, 5 * 60 * 1000);
  });
})();